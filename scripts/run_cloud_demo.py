"""Start the local AWS practice server; never deploys or loads AWS credentials."""
import uvicorn

if __name__ == "__main__":
    print("CarbonIQ AWS practice mode: S3 and DynamoDB are emulated in memory.")
    print("No AWS credentials, hosting, cloud resources or Bedrock model calls are used.")
    print("Open the frontend with: cd frontend; npm.cmd run dev:demo")
    uvicorn.run("carboniq.cloud.demo:app", host="127.0.0.1", port=8001)
