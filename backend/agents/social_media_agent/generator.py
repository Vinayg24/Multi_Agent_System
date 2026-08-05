import logging
import json
import asyncio
from datetime import datetime, timedelta
from typing import Optional
from pydantic import BaseModel
from config.settings import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


class GeneratedPost(BaseModel):
    platform: str
    variant_number: int
    content: str
    hashtags: list[str]
    suggested_time: str
    character_count: int
    content_type: str


class GenerationResult(BaseModel):
    posts: list[GeneratedPost]
    total_variants: int
    model_used: str
    tokens_used: int


class SocialMediaGenerator:

    PLATFORM_CONFIGS = {
        "linkedin": {
            "min_length": 800,
            "max_length": 2000,
            "hashtag_count": 5,
            "tone": "professional, authoritative, expert",
            "format": "Start with a powerful hook. Share insight or data. End with thought-provoking CTA.",
            "best_days": ["Tuesday", "Wednesday", "Thursday"],
            "best_time": "09:00"
        },
        "instagram": {
            "min_length": 100,
            "max_length": 300,
            "hashtag_count": 15,
            "tone": "warm, inspiring, visual, conversational",
            "format": "Start with emoji. Short impactful caption. Inspire action.",
            "best_days": ["Monday", "Tuesday", "Friday"],
            "best_time": "11:00"
        },
        "facebook": {
            "min_length": 200,
            "max_length": 600,
            "hashtag_count": 5,
            "tone": "community-focused, friendly, engaging",
            "format": "Tell a story. Be conversational. Ask a question at the end.",
            "best_days": ["Wednesday", "Thursday", "Friday"],
            "best_time": "13:00"
        },
        "twitter": {
            "min_length": 100,
            "max_length": 260,
            "hashtag_count": 3,
            "tone": "punchy, direct, impactful",
            "format": "Strong opening statement or surprising fact. Clear and concise.",
            "best_days": ["Monday", "Wednesday", "Friday"],
            "best_time": "09:00"
        }
    }

    def __init__(self):
        self._setup_client()

    def _setup_client(self):
        if settings.USE_FREE_MODELS or not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY == "not-needed":
            from groq import Groq
            self.client = Groq(api_key=settings.GROQ_API_KEY)
            self.model = "llama-3.3-70b-versatile"
            self.provider = "groq"
        else:
            from openai import OpenAI
            self.client = OpenAI(api_key=settings.OPENAI_API_KEY)
            self.model = "gpt-4o"
            self.provider = "openai"

        logger.info(f"Generator using {self.provider}: {self.model}")

    async def generate_all_platforms(
        self,
        extracted_text: str,
        summary: str,
        topic_tags: list[str],
        content_type: str,
        hospital_name: str = "Apollo Hospitals",
        variants_per_platform: int = 3
    ) -> GenerationResult:

        all_posts = []
        total_tokens = 0

        for platform in ["linkedin", "instagram", "facebook", "twitter"]:
            config = self.PLATFORM_CONFIGS[platform]

            for variant_num in range(1, variants_per_platform + 1):

                prompt = self._build_prompt(
                    platform=platform,
                    config=config,
                    extracted_text=extracted_text,
                    summary=summary,
                    topic_tags=topic_tags,
                    content_type=content_type,
                    hospital_name=hospital_name,
                    variant_num=variant_num
                )

                result = await self._call_llm(prompt, platform)

                if result["success"]:
                    content = result["content"]
                    hashtags = self._extract_hashtags(content, platform, topic_tags)
                    clean_content = self._clean_content(content, platform)
                    suggested_time = self._get_suggested_time(platform, variant_num)

                    post = GeneratedPost(
                        platform=platform,
                        variant_number=variant_num,
                        content=clean_content,
                        hashtags=hashtags,
                        suggested_time=suggested_time,
                        character_count=len(clean_content),
                        content_type=content_type
                    )
                    all_posts.append(post)
                    total_tokens += result.get("tokens", 0)

                    logger.info(
                        f"Generated {platform} variant {variant_num}: "
                        f"{len(clean_content)} chars"
                    )
                else:
                    fallback = self._get_fallback_content(
                        platform, summary, hospital_name, variant_num
                    )
                    all_posts.append(fallback)

        return GenerationResult(
            posts=all_posts,
            total_variants=len(all_posts),
            model_used=self.model,
            tokens_used=total_tokens
        )

    def _build_prompt(
        self,
        platform: str,
        config: dict,
        extracted_text: str,
        summary: str,
        topic_tags: list[str],
        content_type: str,
        hospital_name: str,
        variant_num: int
    ) -> str:

        style_instructions = {
            1: "Write in an informative and educational style",
            2: "Write in an inspiring and motivational style",
            3: "Write in a story-telling and personal style"
        }

        style = style_instructions.get(variant_num, style_instructions[1])

        return f"""You are an expert healthcare social media content writer for {hospital_name}.

Create a {platform.upper()} post based on the following healthcare content.

CONTENT SUMMARY:
{summary}

KEY TOPICS: {", ".join(topic_tags)}
CONTENT TYPE: {content_type}
VARIANT STYLE: {style}

PLATFORM REQUIREMENTS FOR {platform.upper()}:
- Tone: {config["tone"]}
- Format: {config["format"]}
- Length: {config["min_length"]}-{config["max_length"]} characters
- Include {config["hashtag_count"]} relevant hashtags at the end

RULES:
1. Write ONLY the post content
2. Make it specific to {hospital_name}
3. Include a clear call-to-action
4. Use healthcare-appropriate language
5. Do NOT use fake statistics unless from the content
6. Do NOT mention patient names or private info
7. Make it engaging and shareable
8. For Twitter: stay under 260 characters total
9. End with hashtags on a new line

SOURCE CONTENT (use for accuracy):
{extracted_text[:2000]}

Write the {platform} post now:"""

    async def _call_llm(
        self,
        prompt: str,
        platform: str
    ) -> dict:
        import asyncio
        
        max_tokens = 500 if platform == "twitter" else 1500

        def sync_call():
            try:
                if self.provider == "groq":
                    response = self.client.chat.completions.create(
                        model=self.model,
                        messages=[
                            {
                                "role": "system",
                                "content": "You are a professional healthcare social media content writer. Write engaging, accurate, and platform-appropriate content."
                            },
                            {
                                "role": "user",
                                "content": prompt
                            }
                        ],
                        max_tokens=max_tokens,
                        temperature=0.75
                    )
                else:
                    response = self.client.chat.completions.create(
                        model=self.model,
                        messages=[
                            {
                                "role": "system",
                                "content": "You are a professional healthcare social media content writer."
                            },
                            {
                                "role": "user",
                                "content": prompt
                            }
                        ],
                        max_tokens=max_tokens,
                        temperature=0.75
                    )

                content = response.choices[0].message.content.strip()
                tokens = response.usage.total_tokens if response.usage else 0

                return {
                    "success": True,
                    "content": content,
                    "tokens": tokens
                }

            except Exception as e:
                logger.error(f"LLM call failed for {platform}: {str(e)}")

                if self.provider == "openai":
                    try:
                        from groq import Groq
                        fallback_client = Groq(api_key=settings.GROQ_API_KEY)
                        fallback_response = fallback_client.chat.completions.create(
                            model="llama-3.3-70b-versatile",
                            messages=[{"role": "user", "content": prompt}],
                            max_tokens=max_tokens
                        )
                        return {
                            "success": True,
                            "content": fallback_response.choices[0].message.content.strip(),
                            "tokens": 0
                        }
                    except Exception as e2:
                        logger.error(f"Fallback also failed: {str(e2)}")

                return {"success": False, "error": str(e)}
        
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, sync_call)
        return result

    def _extract_hashtags(
        self,
        content: str,
        platform: str,
        topic_tags: list[str]
    ) -> list[str]:

        hashtags = []

        lines = content.split("\n")
        for line in lines:
            words = line.split()
            for word in words:
                if word.startswith("#") and len(word) > 2:
                    hashtags.append(word)

        if not hashtags:
            config = self.PLATFORM_CONFIGS[platform]
            count = config["hashtag_count"]
            base_tags = [
                "#Healthcare", "#Hospital", "#MedicalCare",
                "#HealthTips", "#Wellness", "#PatientCare",
                "#HealthAwareness", "#MedicalAdvice"
            ]
            topic_hashtags = [f"#{tag.replace('-', '').title()}" for tag in topic_tags[:3]]
            hashtags = (topic_hashtags + base_tags)[:count]

        return hashtags[:self.PLATFORM_CONFIGS[platform]["hashtag_count"]]

    def _clean_content(self, content: str, platform: str) -> str:
        lines = content.split("\n")
        clean_lines = []

        for line in lines:
            if not all(word.startswith("#") for word in line.split() if word):
                clean_lines.append(line)

        clean = "\n".join(clean_lines).strip()

        if platform == "twitter" and len(clean) > 260:
            clean = clean[:257] + "..."

        return clean

    def _get_suggested_time(self, platform: str, variant_num: int) -> str:
        config = self.PLATFORM_CONFIGS[platform]
        days_offset = {"linkedin": 1, "instagram": 2, "facebook": 3, "twitter": 0}
        offset = days_offset.get(platform, 0) + (variant_num - 1) * 2

        suggested_date = datetime.utcnow() + timedelta(days=offset)
        return f"{suggested_date.strftime('%Y-%m-%d')}T{config['best_time']}:00"

    def _get_fallback_content(
        self,
        platform: str,
        summary: str,
        hospital_name: str,
        variant_num: int
    ) -> GeneratedPost:

        fallback_content = {
            "linkedin": f"At {hospital_name}, we are committed to delivering excellence in healthcare. {summary[:300]} Learn more about our services and how we can support your health journey. #Healthcare #Hospital #MedicalExcellence",
            "instagram": f"🏥 {hospital_name} — Caring for you every step of the way! {summary[:150]} #Healthcare #Hospital #Wellness",
            "facebook": f"Did you know? {summary[:200]} At {hospital_name}, our expert team is here to help. Contact us today to learn more about our comprehensive healthcare services!",
            "twitter": f"{hospital_name}: {summary[:200]} #Healthcare #Hospital"
        }

        content = fallback_content.get(platform, summary[:200])
        suggested_time = self._get_suggested_time(platform, variant_num)

        return GeneratedPost(
            platform=platform,
            variant_number=variant_num,
            content=content,
            hashtags=["#Healthcare", "#Hospital", "#MedicalCare"],
            suggested_time=suggested_time,
            character_count=len(content),
            content_type="general"
        )


social_media_generator = SocialMediaGenerator()
