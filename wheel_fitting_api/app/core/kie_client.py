import aiohttp
import logging
from app.core.config import settings

logger = logging.getLogger(__name__)

class KieClient:
    def __init__(self):
        self.api_key = settings.KIE_AI_API_KEY
        self.base_url = "https://api.kie.ai/api/v1"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    async def create_fitting_task(self, image_url: str, fitting_type: str, callback_url: str, prompt: str = "", model: str = "nano-banana-2"):
        aspect_ratio = "3:4" if fitting_type == "double" else "auto"
        payload = {
            "model": model, 
            "callBackUrl": callback_url,
            "input": {
                "prompt": prompt, 
                "image_input": [image_url],
                "aspect_ratio": aspect_ratio,
                "resolution": "1K",
                "output_format": "png"
            }
        }
        endpoint = f"{self.base_url}/jobs/createTask"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(endpoint, headers=self.headers, json=payload) as response:
                    data = await response.json()
                    # Исправлено: Kie.ai возвращает {"code": 200, "data": {"taskId": "..."}}
                    if response.status == 200 and data.get("code") == 200:
                        inner_data = data.get("data", {})
                        job_id = inner_data.get("taskId") or inner_data.get("id")
                        if job_id:
                            return job_id
                    error_msg = f"Kie.ai error status {response.status}: {data}"
                    logger.error(error_msg)
                    print(f"DEBUG Error: {error_msg}")
                    return None
        except Exception as e:
            error_msg = f"Kie.ai exception: {e}"
            logger.error(error_msg)
            print(f"DEBUG Exception: {error_msg}")
            return None

kie_client = KieClient()
