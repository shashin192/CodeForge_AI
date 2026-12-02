import httpx
from app.config import settings

def main():
    url = f"{settings.LLM_BASE_URL.rstrip('/')}/models"

    headers = {
        "Authorization": f"Bearer {settings.LLM_API_KEY}",
        "Accept": "application/json",
    }

    response = httpx.get(url, headers=headers, timeout=30)

    print("Endpoint:", url)
    print("HTTP Status:", response.status_code)

    if response.is_success:
        print("Authentication successful.")
        models = response.json().get("data", [])
        print("Models returned:", len(models))
    else:
        print("Response:", response.text[:500])

if __name__ == "__main__":
    main()