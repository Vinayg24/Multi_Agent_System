"""
Model router for routing LLM calls to appropriate providers and models.

Supports free mode (Groq) and production mode (OpenAI, Anthropic).
"""
import json
from dataclasses import dataclass

from anthropic import Anthropic
from chromadb.utils import embedding_functions
from groq import Groq
from openai import OpenAI

from config.settings import get_settings
from observability.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ModelConfig:
    """Configuration for a model provider."""
    model_name: str
    client: any
    provider: str
    is_free: bool


class ModelRouter:
    """Router for selecting appropriate LLM models based on task type and mode."""
    
    def __init__(self):
        """Initialize the model router with clients."""
        self.settings = get_settings()
        self._setup_clients()
    
    def _setup_clients(self):
        """Set up API clients based on configuration."""
        # Always set up Google client (used for OCR regardless of mode)
        import google.generativeai as genai
        genai.configure(api_key=self.settings.google_api_key)
        self.google_client = genai
        
        if self.settings.USE_FREE_MODELS:
            # Free mode: Use Groq
            self.groq_client = Groq(api_key=self.settings.groq_api_key)
        else:
            # Production mode: Use OpenAI and Anthropic
            self.openai_client = OpenAI(api_key=self.settings.openai_api_key)
            self.anthropic_client = Anthropic(api_key=self.settings.anthropic_api_key)
    
    def get_client(self, task_type: str) -> ModelConfig:
        """
        Get the appropriate client and model for a given task type.
        
        Args:
            task_type: Type of task (content_generation, classification, 
                      sentiment, escalation, analytics, ocr)
            
        Returns:
            ModelConfig with model_name, client, provider, and is_free
            
        Raises:
            ValueError: If task_type is not recognized
        """
        if self.settings.USE_FREE_MODELS:
            # Free mode mappings
            model_mappings = {
                "content_generation": ModelConfig(
                    model_name="llama-3.3-70b-versatile",
                    client=self.groq_client,
                    provider="groq",
                    is_free=True,
                ),
                "classification": ModelConfig(
                    model_name="llama-3.1-8b-instant",
                    client=self.groq_client,
                    provider="groq",
                    is_free=True,
                ),
                "sentiment": ModelConfig(
                    model_name="mixtral-8x7b-32768",
                    client=self.groq_client,
                    provider="groq",
                    is_free=True,
                ),
                "escalation": ModelConfig(
                    model_name="llama-3.3-70b-versatile",
                    client=self.groq_client,
                    provider="groq",
                    is_free=True,
                ),
                "analytics": ModelConfig(
                    model_name="llama-3.1-8b-instant",
                    client=self.groq_client,
                    provider="groq",
                    is_free=True,
                ),
                "ocr": ModelConfig(
                    model_name="gemini-2.0-flash",
                    client=self.google_client,
                    provider="google",
                    is_free=True,
                ),
            }
        else:
            # Production mode mappings
            model_mappings = {
                "content_generation": ModelConfig(
                    model_name="gpt-4.1",
                    client=self.openai_client,
                    provider="openai",
                    is_free=False,
                ),
                "classification": ModelConfig(
                    model_name="gpt-4o-mini",
                    client=self.openai_client,
                    provider="openai",
                    is_free=False,
                ),
                "sentiment": ModelConfig(
                    model_name="claude-haiku-4-5",
                    client=self.anthropic_client,
                    provider="anthropic",
                    is_free=False,
                ),
                "escalation": ModelConfig(
                    model_name="claude-sonnet-4-5",
                    client=self.anthropic_client,
                    provider="anthropic",
                    is_free=False,
                ),
                "analytics": ModelConfig(
                    model_name="gpt-4o-mini",
                    client=self.openai_client,
                    provider="openai",
                    is_free=False,
                ),
                "ocr": ModelConfig(
                    model_name="gemini-2.0-flash",
                    client=self.google_client,
                    provider="google",
                    is_free=True,
                ),
            }
        
        if task_type not in model_mappings:
            raise ValueError(
                f"Unknown task_type: {task_type}. "
                f"Valid types: content_generation, classification, "
                f"sentiment, escalation, analytics, ocr"
            )
        
        return model_mappings[task_type]
    
    def get_embedding_function(self):
        """
        Get the ChromaDB embedding function.
        
        Uses the built-in default embedding function which is free
        and runs locally without requiring an API key.
        
        Returns:
            ChromaDB embedding function
        """
        return embedding_functions.DefaultEmbeddingFunction()
    
    def call_llm(
        self,
        task_type: str,
        prompt: str,
        system_prompt: str = None,
        max_tokens: int = 1000,
    ) -> str:
        """
        Call the appropriate LLM for the given task type.
        
        Args:
            task_type: Type of task
            prompt: User prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens to generate
            
        Returns:
            Response text as a string
            
        Raises:
            Exception: If the LLM call fails
        """
        model_config = self.get_client(task_type)
        
        try:
            if model_config.provider == "groq":
                # Groq API (same format as OpenAI)
                response = model_config.client.chat.completions.create(
                    model=model_config.model_name,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=max_tokens,
                )
                response_text = response.choices[0].message.content
                
            elif model_config.provider == "openai":
                # OpenAI API
                response = model_config.client.chat.completions.create(
                    model=model_config.model_name,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=max_tokens,
                )
                response_text = response.choices[0].message.content
                
            elif model_config.provider == "anthropic":
                # Anthropic API
                response = model_config.client.messages.create(
                    model=model_config.model_name,
                    max_tokens=max_tokens,
                    system=system_prompt,
                    messages=[{"role": "user", "content": prompt}],
                )
                response_text = response.content[0].text
                
            elif model_config.provider == "google":
                # Google API (for OCR)
                model = self.google_client.GenerativeModel(model_config.model_name)
                response = model.generate_content(prompt)
                response_text = response.text
                
            else:
                raise ValueError(f"Unknown provider: {model_config.provider}")
            
            # Log the call
            logger.info(
                json.dumps({
                    "event": "llm_call",
                    "task_type": task_type,
                    "model": model_config.model_name,
                    "provider": model_config.provider,
                    "is_free": model_config.is_free,
                    "prompt_length": len(prompt),
                })
            )
            
            return response_text
            
        except Exception as e:
            logger.error(
                f"LLM call failed for task_type={task_type}, "
                f"model={model_config.model_name}, provider={model_config.provider}: {str(e)}"
            )
            raise


# Global instance for use across the application
model_router = ModelRouter()
