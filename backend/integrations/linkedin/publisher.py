import httpx
from config.settings import get_settings

settings = get_settings()

LINKEDIN_POSTS_URL = "https://api.linkedin.com/v2/ugcPosts"


async def publish_post(access_token: str, author_urn: str, content: str) -> dict:
    """
    Publish a text-only post to LinkedIn via the UGC Posts API.

    Args:
        access_token: LinkedIn OAuth access token for the author.
        author_urn:   The LinkedIn person URN (the "sub" claim from /userinfo,
                      used as urn:li:person:<author_urn>).
        content:      Post body text.

    Returns:
        Parsed JSON response from LinkedIn (contains the new post URN).

    Raises:
        httpx.HTTPStatusError: If LinkedIn returns a non-2xx status.
    """
    payload = {
        "author": f"urn:li:person:{author_urn}",
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": content},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {
            "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"
        },
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(
            LINKEDIN_POSTS_URL,
            json=payload,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "X-Restli-Protocol-Version": "2.0.0",
            },
        )
        response.raise_for_status()
        return response.json()
