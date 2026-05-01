import httpx
from app.config import settings

SMS_URL = "https://106.ihuyi.com/webservice/sms.php?method=Submit"


async def send_sms(phone: str, content: str) -> bool:
    params = {
        "account": settings.sms_account,
        "password": settings.sms_password,
        "mobile": phone,
        "content": content,
        "format": "json",
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0)) as client:
        resp = await client.post(SMS_URL, data=params)
        data = resp.json()
    return data.get("code") == 2
