import httpx
import json
import logging
import asyncio
from datetime import datetime
from config.settings import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


class N8NPublisher:
    """
    Publishes approved posts to social media
    via n8n workflows.
    
    Flow:
    1. FastAPI calls n8n webhook with post data
    2. n8n publishes to the platform
    3. n8n calls back FastAPI with result
    """
    
    def __init__(self):
        self.webhook_url = settings.N8N_PUBLISH_WEBHOOK_URL
        self.callback_secret = settings.PUBLISH_CALLBACK_SECRET
    
    async def publish_post(
        self,
        post_id: str,
        platform: str,
        content: str,
        tenant_id: str,
        scheduled_for: str = None,
        hashtags: list = None,
        image_url: str = None
    ) -> dict:
        """
        Send post to n8n for publishing.
        Returns immediately — n8n calls back when done.
        """
        
        payload = {
            "post_id": post_id,
            "platform": platform,
            "content": content,
            "tenant_id": tenant_id,
            "scheduled_for": scheduled_for or datetime.utcnow().isoformat(),
            "hashtags": hashtags or [],
            "image_url": image_url or "",
            "callback_url": f"{settings.FASTAPI_INTERNAL_URL}/api/v1/internal/publish-callback",
            "callback_secret": self.callback_secret,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        logger.info(f"Sending post {post_id} to n8n for {platform} publishing")
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.webhook_url,
                    json=payload,
                    headers={
                        "Content-Type": "application/json"
                    }
                )
                
                if response.status_code in [200, 201]:
                    logger.info(
                        f"Post {post_id} sent to n8n successfully"
                    )
                    return {
                        "success": True,
                        "message": "Post sent to n8n for publishing",
                        "n8n_response": response.json()
                        if response.text else {}
                    }
                else:
                    logger.error(
                        f"n8n webhook failed: {response.status_code} {response.text}"
                    )
                    return {
                        "success": False,
                        "error": f"n8n error: {response.status_code}",
                        "details": response.text
                    }
                    
        except httpx.ConnectError:
            logger.error("Cannot connect to n8n. Is it running?")
            return {
                "success": False,
                "error": "Cannot connect to n8n webhook",
                "details": "Check n8n is running at localhost:5678"
            }
        except Exception as e:
            logger.error(f"Publish error: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def publish_to_all_platforms(
        self,
        post_variants: list,
        tenant_id: str
    ) -> dict:
        """
        Publish approved variants to all platforms.
        Each platform variant is sent separately.
        """
        results = {}
        
        for variant in post_variants:
            platform = variant.get("platform")
            result = await self.publish_post(
                post_id=str(variant.get("id")),
                platform=platform,
                content=variant.get("content"),
                tenant_id=tenant_id,
                hashtags=variant.get("hashtags", []),
                image_url=variant.get("image_url")
            )
            results[platform] = result
            
            logger.info(
                f"Platform {platform}: "
                f"{'success' if result['success'] else 'failed'}"
            )
        
        return results

    async def publish_direct_linkedin(
        self,
        post_id: str,
        content: str,
        hashtags: list,
        tenant_id: str,
        media_path: str = None
    ) -> dict:
        """Direct LinkedIn publishing as fallback if n8n is not available."""
        try:
            from integrations.linkedin import linkedin_publisher
            publisher = linkedin_publisher
            
            full_content = content
            if hashtags:
                full_content += "\n\n" + " ".join(hashtags)
            
            result = await publisher.publish(full_content, media_path=media_path)
            
            if result.get("success"):
                callback_data = {
                    "post_id": post_id,
                    "platform": "linkedin",
                    "tenant_id": tenant_id,
                    "success": True,
                    "platform_post_id": result.get("platform_post_id", ""),
                    "error_message": None,
                    "published_at": datetime.utcnow().isoformat(),
                    "callback_secret": self.callback_secret
                }
                
                async with httpx.AsyncClient(timeout=10.0) as client:
                    try:
                        await client.post(
                            f"{settings.FASTAPI_INTERNAL_URL}/api/v1/internal/publish-callback",
                            json=callback_data
                        )
                    except Exception as e:
                        logger.warning(f"Callback to FASTAPI_INTERNAL_URL failed: {str(e)}. Trying local fallback.")
                        try:
                            await client.post(
                                "http://localhost:8000/api/v1/internal/publish-callback",
                                json=callback_data
                            )
                        except Exception as e2:
                            logger.error(f"Local fallback callback failed: {str(e2)}")
            
            return result
        except Exception as e:
            logger.error(f"Direct LinkedIn publish failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def publish_post(
        self,
        post_id: str,
        platform: str,
        content: str,
        tenant_id: str,
        scheduled_for: str = None,
        hashtags: list = None,
        image_url: str = None,
        drive_file_id: str = None,
        file_name: str = None,
        file_type: str = None,
    ) -> dict:
        """Send post to n8n for publishing with direct fallback."""
        # Try n8n first
        result = await self._try_n8n(
            post_id, platform, content, tenant_id,
            scheduled_for, hashtags, image_url,
            drive_file_id, file_name, file_type
        )
        
        if not result["success"]:
            # Fall back to direct API
            if platform == "linkedin":
                logger.info("n8n failed, falling back to direct LinkedIn publishing")
                temp_file_path = None
                if drive_file_id and file_name and file_type:
                    try:
                        from integrations.google_drive import download_file_from_drive
                        ext_to_mime = {
                            "pdf": "application/pdf",
                            "png": "image/png",
                            "jpg": "image/jpeg",
                            "jpeg": "image/jpeg",
                            "gif": "image/gif",
                            "webp": "image/webp",
                            "mp4": "video/mp4",
                            "mov": "video/quicktime",
                            "avi": "video/x-msvideo",
                            "webm": "video/webm",
                        }
                        mime_type = ext_to_mime.get(file_type.lower(), "application/octet-stream")
                        
                        temp_file_path, _ = await asyncio.to_thread(
                            download_file_from_drive,
                            drive_file_id,
                            file_name,
                            mime_type,
                        )
                    except Exception as e:
                        logger.error(f"Failed to download media for fallback: {e}")
                
                try:
                    return await self.publish_direct_linkedin(
                        post_id, content, hashtags or [], tenant_id, media_path=temp_file_path
                    )
                finally:
                    if temp_file_path:
                        try:
                            import os
                            if os.path.exists(temp_file_path):
                                os.remove(temp_file_path)
                        except Exception as e:
                            logger.error(f"Failed to delete fallback temp file: {e}")
        
        return result
    
    async def _try_n8n(
        self,
        post_id: str,
        platform: str,
        content: str,
        tenant_id: str,
        scheduled_for: str = None,
        hashtags: list = None,
        image_url: str = None,
        drive_file_id: str = None,
        file_name: str = None,
        file_type: str = None,
    ) -> dict:
        """Try to publish via n8n webhook."""
        payload = {
            "post_id": post_id,
            "platform": platform,
            "content": content,
            "tenant_id": tenant_id,
            "scheduled_for": scheduled_for or datetime.utcnow().isoformat(),
            "hashtags": hashtags or [],
            "image_url": image_url or "",
            "drive_file_id": drive_file_id or "",
            "file_name": file_name or "",
            "file_type": file_type or "",
            "callback_url": f"{settings.FASTAPI_INTERNAL_URL}/api/v1/internal/publish-callback",
            "callback_secret": self.callback_secret,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        logger.info(f"Sending post {post_id} to n8n for {platform} publishing")
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.webhook_url,
                    json=payload,
                    headers={"Content-Type": "application/json"}
                )
                
                if response.status_code in [200, 201]:
                    logger.info(f"Post {post_id} sent to n8n successfully")
                    return {
                        "success": True,
                        "message": "Post sent to n8n for publishing",
                        "n8n_response": response.json() if response.text else {}
                    }
                else:
                    logger.error(f"n8n webhook failed: {response.status_code} {response.text}")
                    return {
                        "success": False,
                        "error": f"n8n error: {response.status_code}",
                        "details": response.text
                    }
                    
        except httpx.ConnectError:
            logger.error("Cannot connect to n8n. Is it running?")
            return {
                "success": False,
                "error": "Cannot connect to n8n webhook",
                "details": "Check n8n is running at localhost:5678"
            }
        except Exception as e:
            logger.error(f"Publish error: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    



# Singleton instance
n8n_publisher = N8NPublisher()
