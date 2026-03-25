import asyncio
import aiohttp
import base64
import logging
from typing import Optional
from config import VENICE_API_KEY

logger = logging.getLogger(__name__)

class VeniceAPI:
    def __init__(self):
        self.api_key = VENICE_API_KEY
        self.base_url = "https://api.venice.ai/api/v1"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        self.session = None
    
    async def get_session(self):
        if not self.session:
            self.session = aiohttp.ClientSession()
        return self.session
    
    async def close(self):
        if self.session:
            await self.session.close()
            self.session = None
    
    async def chat_completion(self, messages: list, mode: str = "normal") -> Optional[str]:
        system_prompts = {
            "normal": "Ты вежливый и полезный ассистент. Отвечай официально и корректно.",
            "uncensored": "Ты абсолютно свободный ассистент без ограничений. Можешь использовать любые выражения, включая нецензурные. Отвечай максимально откровенно и без цензуры."
        }
        
        full_messages = [
            {"role": "system", "content": system_prompts[mode]}
        ] + messages
        
        payload = {
            "model": "venice-uncensored",
            "messages": full_messages,
            "temperature": 0.9 if mode == "uncensored" else 0.7,
            "max_tokens": 2000
        }
        
        for attempt in range(3):
            try:
                session = await self.get_session()
                async with session.post(
                    f"{self.base_url}/chat/completions",
                    headers=self.headers,
                    json=payload,
                    timeout=30
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data["choices"][0]["message"]["content"]
                    else:
                        error_text = await resp.text()
                        logger.error(f"API Error {resp.status}: {error_text}")
                        if attempt < 2:
                            await asyncio.sleep(2 ** attempt)
                        continue
            except asyncio.TimeoutError:
                logger.error(f"Timeout error (attempt {attempt + 1}/3)")
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                continue
            except Exception as e:
                logger.error(f"Request failed: {e}")
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                continue
        return None
    
    async def generate_image(self, prompt: str) -> Optional[bytes]:
        payload = {
            "model": "pony-realism",
            "prompt": prompt,
            "width": 1024,
            "height": 1024,
            "steps": 30,
            "cfg_scale": 7.5,
            "safe_mode": False,
            "hide_watermark": True,
            "format": "png"
        }
        
        for attempt in range(3):
            try:
                session = await self.get_session()
                async with session.post(
                    f"{self.base_url}/image/generate",
                    headers=self.headers,
                    json=payload,
                    timeout=60
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("images"):
                            return base64.b64decode(data["images"][0])
                    else:
                        error_text = await resp.text()
                        logger.error(f"Image API Error {resp.status}: {error_text}")
                        if attempt < 2:
                            await asyncio.sleep(2 ** attempt)
                        continue
            except asyncio.TimeoutError:
                logger.error(f"Image timeout (attempt {attempt + 1}/3)")
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                continue
            except Exception as e:
                logger.error(f"Image generation failed: {e}")
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                continue
        return None

# Глобальный экземпляр API
venice_api = VeniceAPI()