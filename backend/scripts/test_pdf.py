"""Test document asset registration on LinkedIn."""
import asyncio
import httpx
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

async def test():
    from config.settings import get_settings
    settings = get_settings()
    token = settings.LINKEDIN_ACCESS_TOKEN
    org_id = settings.LINKEDIN_ORGANIZATION_ID
    owner_urn = f"urn:li:organization:{org_id}"

    async with httpx.AsyncClient(timeout=15.0) as client:
        # Check document recipe
        recipe = "urn:li:digitalmediaRecipe:feedshare-document"
        
        register_payload = {
            "registerUploadRequest": {
                "recipes": [recipe],
                "owner": owner_urn,
                "supportedUploadMechanism": ["SYNCHRONOUS_UPLOAD"],
                "serviceRelationships": [
                    {
                        "relationshipType": "OWNER",
                        "identifier": "urn:li:userGeneratedContent",
                    }
                ],
            }
        }
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": "202304",
        }
        
        print("Testing document registration with OWNER and feedshare-document:")
        resp = await client.post(
            "https://api.linkedin.com/v2/assets?action=registerUpload",
            json=register_payload,
            headers=headers
        )
        print("Status:", resp.status_code)
        print("Response:", resp.text)

if __name__ == "__main__":
    asyncio.run(test())
