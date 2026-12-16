import io, time, zipfile
import boto3
from botocore.exceptions import ClientError

REGION = "ap-south-1"
FUNCTION = "hybridapp"

client = boto3.client("lambda", region_name=REGION)

def wait_until_idle():
    for _ in range(60):
        cfg = client.get_function(FunctionName=FUNCTION)["Configuration"]
        status = cfg.get("LastUpdateStatus")
        print("Lambda update status:", status)
        if status == "Successful":
            return cfg
        if status == "Failed":
            raise SystemExit("Lambda update failed: " + str(cfg.get("LastUpdateStatusReason")))
        time.sleep(3)
    raise SystemExit("Timed out waiting for Lambda")

buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    z.write("app.py")

wait_until_idle()
for attempt in range(10):
    try:
        client.update_function_code(FunctionName=FUNCTION, ZipFile=buf.getvalue())
        break
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceConflictException":
            print("Update in progress, retrying...")
            time.sleep(5)
        else:
            raise
else:
    raise SystemExit("Could not update Lambda after retries")

cfg = wait_until_idle()
print("Deployed to Lambda:", FUNCTION, "last modified", cfg["LastModified"])
