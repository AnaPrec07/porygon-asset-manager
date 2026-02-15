"""
Authenticate: This module contains functions for credentials authentication and secret manager connections.
"""


import os
import logging
from google.oauth2 import service_account
from google.cloud import secretmanager
from dotenv import load_dotenv
import json

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
load_dotenv()
project_id = os.environ["PROJECT_ID"]
secret_id = os.environ["SA_CREDENTIALS"]


def access_sa_credentials(version_id ="latest"):
    """
    Access the payload for a secret version.
    """
    # Create the Secret Manager client.
    client = secretmanager.SecretManagerServiceClient()

    # Build the resource name of the secret version.
    name = f"projects/{project_id}/secrets/{secret_id}/versions/{version_id}"

    # Access the secret version.
    response = client.access_secret_version(request={"name": name})

    # Load as json file
    secret_file = json.loads(response.payload.data)


    return secret_file

def get_sa_credentials():
    sa_credentials = service_account.Credentials.from_service_account_info(
        access_sa_credentials(),
        scopes=[
            "https://www.googleapis.com/auth/cloud-platform",
            "https://www.googleapis.com/auth/bigquery",
        ]
    )
    return sa_credentials


