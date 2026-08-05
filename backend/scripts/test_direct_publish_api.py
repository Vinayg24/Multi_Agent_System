"""Script to test calling the direct publish endpoint with admin authentication."""
import asyncio
import httpx
import json

async def run_test():
    # Login to get access token
    login_url = "http://localhost:8000/api/v1/auth/login"
    params = {
        "email": "admin@hellohospital.com",
        "password": "Admin@123456"
    }
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        # Step 1: Login
        print("Logging in...")
        resp = await client.post(login_url, params=params)
        if resp.status_code != 200:
            print(f"Login failed: {resp.status_code} - {resp.text}")
            return
            
        token = resp.json().get("access_token")
        print("Login successful. Access token received.")
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        # Step 2: Call publish-direct for the target post
        post_id = "ec07b140-85bc-4482-86ed-154a02b3a26f"
        publish_url = f"http://localhost:8000/api/v1/posts/{post_id}/publish-direct"
        
        payload = {
            "edited_content": ""
        }
        
        print(f"Calling publish-direct for post {post_id}...")
        resp = await client.post(publish_url, json=payload, headers=headers)
        print("Status Code:", resp.status_code)
        try:
            print("Response:", json.dumps(resp.json(), indent=2))
        except Exception:
            print("Response text:", resp.text)

if __name__ == "__main__":
    asyncio.run(run_test())
