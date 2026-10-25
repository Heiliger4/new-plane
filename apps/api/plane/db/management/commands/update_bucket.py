"""
Check the file bucket and what the storage access key may do with it.

Files are private: the app hands out short-lived signed URLs. Plane's original version of this command made every
existing object public (and wrote a public-read policy on the whole bucket while "checking" permissions); this one
only reads and reports, and never changes the bucket's policy.
"""

# Python imports
import os

# Third party imports
import boto3
from botocore.exceptions import ClientError

# Django imports
from django.core.management import BaseCommand

TEST_KEY = "eaglelion-permission-check.txt"


class Command(BaseCommand):
    help = "Check that the file bucket exists and the access key can list, read, write and delete objects"

    def get_s3_client(self):
        return boto3.client(
            "s3",
            endpoint_url=os.environ.get("AWS_S3_ENDPOINT_URL"),
            aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
            region_name=os.environ.get("AWS_REGION"),
            config=boto3.session.Config(signature_version="s3v4"),
        )

    def check_s3_permissions(self, s3_client, bucket_name):
        """What the access key may do, tried on a throwaway object (removed afterwards)."""
        permissions = {"s3:ListBucket": False, "s3:PutObject": False, "s3:GetObject": False, "s3:DeleteObject": False}
        steps = [
            ("s3:ListBucket", lambda: s3_client.list_objects_v2(Bucket=bucket_name, MaxKeys=1)),
            ("s3:PutObject", lambda: s3_client.put_object(Bucket=bucket_name, Key=TEST_KEY, Body=b"check")),
            ("s3:GetObject", lambda: s3_client.get_object(Bucket=bucket_name, Key=TEST_KEY)),
            ("s3:DeleteObject", lambda: s3_client.delete_object(Bucket=bucket_name, Key=TEST_KEY)),
        ]
        for name, step in steps:
            try:
                step()
                permissions[name] = True
            except ClientError as error:
                code = error.response.get("Error", {}).get("Code", "")
                self.stdout.write(f"{name}: {'denied' if code == 'AccessDenied' else code or error}")
        return permissions

    def handle(self, *args, **options):
        bucket_name = os.environ.get("AWS_S3_BUCKET_NAME")
        if not bucket_name:
            self.stdout.write(self.style.ERROR("Please set the AWS_S3_BUCKET_NAME environment variable."))
            return

        s3_client = self.get_s3_client()
        self.stdout.write(self.style.NOTICE("Checking bucket..."))
        try:
            s3_client.head_bucket(Bucket=bucket_name)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == "404":
                self.stdout.write(self.style.ERROR(f"Bucket '{bucket_name}' does not exist (run create_bucket)."))
            else:
                self.stdout.write(self.style.ERROR(f"Bucket '{bucket_name}' can't be reached: {error}"))
            return
        self.stdout.write(self.style.SUCCESS(f"Bucket '{bucket_name}' exists."))

        permissions = self.check_s3_permissions(s3_client, bucket_name)
        missing = [name for name, allowed in permissions.items() if not allowed]
        if missing:
            self.stdout.write(self.style.WARNING(f"The access key is missing: {', '.join(missing)}."))
        else:
            self.stdout.write(self.style.SUCCESS("The access key has the permissions the app needs."))
        self.stdout.write("The bucket's access policy was not changed: files stay private (signed URLs).")
