"""Test script to debug config loading."""
import sys
from pathlib import Path

# Add the app directory to the path
sys.path.insert(0, str(Path(__file__).parent))

from app.config import get_settings

settings = get_settings()

print(f"azure_openai_endpoint: {settings.azure_openai_endpoint}")
print(f"azure_openai_api_key: {settings.azure_openai_api_key[:20] if settings.azure_openai_api_key else None}...")
print(f"azure_openai_deployment: {settings.azure_openai_deployment}")
print(f"azure_openai_api_version: {settings.azure_openai_api_version}")
print(f"azure_ready: {settings.azure_ready}")

if settings.azure_ready:
    print("\n✅ Azure OpenAI is configured correctly")
    try:
        from openai import AzureOpenAI
        client = AzureOpenAI(
            api_key=settings.azure_openai_api_key,
            api_version=settings.azure_openai_api_version,
            azure_endpoint=settings.azure_openai_endpoint,
        )
        print("✅ AzureOpenAI client initialized successfully")
        
        # Test a simple API call
        response = client.chat.completions.create(
            model=settings.azure_openai_deployment,
            messages=[{"role": "user", "content": "Say 'Hello'"}],
            max_tokens=10
        )
        print(f"✅ API call successful: {response.choices[0].message.content}")
    except Exception as e:
        print(f"❌ Error initializing or calling Azure OpenAI: {e}")
else:
    print("\n❌ Azure OpenAI is NOT configured correctly")
    print("Missing fields:")
    if not settings.azure_openai_endpoint:
        print("  - azure_openai_endpoint")
    if not settings.azure_openai_api_key:
        print("  - azure_openai_api_key")
    if not settings.azure_openai_deployment:
        print("  - azure_openai_deployment")

