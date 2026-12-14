import io, time, zipfile
import boto3

REGION = "ap-south-1"
FUNCTION = "hybridapp"

buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    z.write("app.py")

client = boto3.client("lambda", region_name=REGION)
client.update_function_code(FunctionName=FUNCTION, ZipFile=buf.getvalue())

for _ in range(30):
    cfg = client.get_function(FunctionName=FUNCTION)["Configuration"]
    status = cfg.get("LastUpdateStatus")
    print("Lambda update status:", status)
    if status == "Successful":
        print("Deployed to Lambda:", FUNCTION, "last modified", cfg["LastModified"])
        break
    if status == "Failed":
        raise SystemExit("Lambda update failed: " + str(cfg.get("LastUpdateStatusReason")))
    time.sleep(2)
else:
    raise SystemExit("Timed out waiting for Lambda update")
