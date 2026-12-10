// Local mode remains Phase 1. Demo exercises the AWS adapters without an AWS account.
export const BACKEND_MODE =
  import.meta.env.VITE_BACKEND_MODE ||
  (["demo", "aws", "aws-local"].includes(import.meta.env.MODE)
    ? import.meta.env.MODE
    : "local");
export const IS_CLOUD = ["demo", "aws", "aws-local"].includes(BACKEND_MODE);
export const IS_AWS = BACKEND_MODE === "aws";
const API = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
let credentials = null;
export function signedIn() {
  return !!credentials && credentials.expires > Date.now();
}
export function signOut() {
  credentials = null;
  globalThis.dispatchEvent(new Event("carboniq-signout"));
}
export async function responseJson(response) {
  const data = await response.json().catch(() => null);
  if (!response.ok)
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : `Request failed (${response.status}).`,
    );
  if (!data) throw new Error("The API returned an unreadable response.");
  return data;
}
export async function apiRequest(path, options = {}) {
  const headers = { ...options.headers };
  if (IS_AWS) {
    if (!signedIn()) {
      signOut();
      throw new Error("Your sign-in session expired. Please sign in again.");
    }
    headers.Authorization = `Bearer ${credentials.idToken}`;
  }
  return fetch(`${API}${path}`, { ...options, headers }).then(responseJson);
}
export async function cognitoRequest(action, body) {
  const region = import.meta.env.VITE_AWS_REGION || "us-east-1";
  if (!/^[a-z]{2}-[a-z]+-\d$/.test(region))
    throw new Error("The Cognito region is not configured correctly.");
  const response = await fetch(`https://cognito-idp.${region}.amazonaws.com/`, {
    method: "POST",
    headers: {
      "content-type": "application/x-amz-json-1.1",
      "x-amz-target": `AWSCognitoIdentityProviderService.${action}`,
    },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok)
    throw new Error(
      data.message ||
        "Sign-in failed. Ask your administrator to check your account.",
    );
  if (data.AuthenticationResult) {
    const auth = data.AuthenticationResult;
    credentials = {
      idToken: auth.IdToken,
      expires: Date.now() + auth.ExpiresIn * 1000,
    };
  }
  return data;
}
export function signIn(email, password) {
  const clientId = import.meta.env.VITE_COGNITO_CLIENT_ID;
  if (!clientId)
    throw new Error(
      "Cognito is not configured. Use local practice mode until AWS is connected.",
    );
  return cognitoRequest("InitiateAuth", {
    ClientId: clientId,
    AuthFlow: "USER_PASSWORD_AUTH",
    AuthParameters: { USERNAME: email, PASSWORD: password },
  });
}
export function setFirstPassword(username, password, session) {
  return cognitoRequest("RespondToAuthChallenge", {
    ClientId: import.meta.env.VITE_COGNITO_CLIENT_ID,
    ChallengeName: "NEW_PASSWORD_REQUIRED",
    Session: session,
    ChallengeResponses: { USERNAME: username, NEW_PASSWORD: password },
  });
}
const jsonOptions = (body) => ({
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify(body),
});
export const getRecentRuns = () => apiRequest("/api/runs");
export const getInsights = (id) => apiRequest(`/api/runs/${id}/insights`);
export const askAssistant = (id, question) =>
  apiRequest(`/api/runs/${id}/chat`, jsonOptions({ question }));
export async function getCloudReport(id) {
  const { url } = await apiRequest(`/api/runs/${id}/report`);
  // Presigned S3 URLs need no app auth; Phase 3 local URLs use the configured API origin.
  const reportUrl = url.startsWith("/") ? `${API}${url}` : url;
  return fetch(reportUrl).then(responseJson);
}
export async function waitForRun(
  id,
  { onProgress = () => {}, maxWaitMs = 360000, pollMs = 1500 } = {},
) {
  const deadline = Date.now() + maxWaitMs;
  while (Date.now() < deadline) {
    const run = await apiRequest(`/api/runs/${id}`);
    if (run.status === "COMPLETED")
      return { ...(await getCloudReport(id)), file_name: run.file_name };
    if (run.status === "FAILED")
      throw new Error(
        run.error || "Processing failed. Review the CSV and create a new run.",
      );
    onProgress(
      run.status === "UPLOADING"
        ? "Waiting for the uploaded file…"
        : run.status === "RETRYABLE"
          ? "Processing will retry after a temporary error…"
          : "Checking activities and saving results…",
    );
    await new Promise((resolve) => setTimeout(resolve, pollMs));
  }
  throw new Error(
    "This run is still processing. You can reopen it from Saved runs; you do not need to upload it again.",
  );
}
export async function startCloudRun(
  file,
  allowReference,
  { sample = false, onProgress = () => {} } = {},
) {
  let result;
  if (sample) {
    onProgress("Preparing the synthetic sample…");
    result = await apiRequest(
      "/api/sample",
      jsonOptions({
        request_id: crypto.randomUUID(),
        allow_reference: allowReference,
      }),
    );
  } else {
    onProgress("Checking the file and preparing its upload…");
    const digest = await crypto.subtle.digest(
      "SHA-256",
      await file.arrayBuffer(),
    );
    const hash = [...new Uint8Array(digest)]
      .map((byte) => byte.toString(16).padStart(2, "0"))
      .join("");
    result = await apiRequest(
      "/api/runs",
      jsonOptions({
        request_id: crypto.randomUUID(),
        file_name: file.name,
        size_bytes: file.size,
        sha256: hash,
        allow_reference: allowReference,
      }),
    );
    if (result.upload) {
      const form = new FormData();
      Object.entries(result.upload.fields).forEach(([key, value]) =>
        form.append(key, value),
      );
      form.append("file", file);
      onProgress("Uploading the activity file…");
      const uploadUrl = result.upload.url.startsWith("/")
        ? `${API}${result.upload.url}`
        : result.upload.url;
      const response = await fetch(uploadUrl, {
        method: "POST",
        body: form,
      });
      if (!response.ok)
        throw new Error(
          "The file upload failed. Check your connection and try again.",
        );
    }
  }
  return waitForRun(result.run.run_id, { onProgress });
}
