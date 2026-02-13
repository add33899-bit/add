#!/usr/bin/env python3
"""
NanoBanana Pro API - Image generation using Google AI Studio API
Uses urllib instead of requests for compatibility
"""

import sys
import json
import argparse
import base64
import urllib.request
import urllib.error
import ssl
from pathlib import Path

def generate_image_api(prompt: str, output_path: str, api_key: str):
    """Generate image using Imagen 3 API"""

    print(f"🎨 Generating image with NanoBanana Pro API")
    print(f"   Prompt: '{prompt}'")
    print(f"   Output: {output_path}")

    # Imagen 4.0 API endpoint
    url = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-4.0-generate-001:predict?key={api_key}"

    data = {
        "instances": [
            {"prompt": prompt}
        ],
        "parameters": {
            "sampleCount": 1,
            "aspectRatio": "16:9",
            "personGeneration": "ALLOW_ADULT"
        }
    }

    print("   → Sending request to Imagen 3 API...")

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode('utf-8'),
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        # Create SSL context that doesn't verify certificates
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

        with urllib.request.urlopen(req, timeout=180, context=ssl_context) as response:
            result = json.loads(response.read().decode('utf-8'))

            if "predictions" in result and len(result["predictions"]) > 0:
                # Get base64 image data
                image_data = result["predictions"][0].get("bytesBase64Encoded")

                if image_data:
                    # Decode and save
                    img_bytes = base64.b64decode(image_data)
                    output_file = Path(output_path)
                    output_file.parent.mkdir(parents=True, exist_ok=True)
                    output_file.write_bytes(img_bytes)

                    print(f"\n✓ Image saved to: {output_path}")
                    return True
                else:
                    print("❌ No image data in response")
                    print(f"   Response: {result}")
                    return False
            else:
                print("❌ No predictions in response")
                print(f"   Response: {result}")
                return False

    except urllib.error.HTTPError as e:
        print(f"❌ API error: {e.code}")
        error_body = e.read().decode('utf-8')
        print(f"   Response: {error_body}")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description="Generate images with NanoBanana Pro API")
    parser.add_argument("--prompt", required=True, help="Image generation prompt")
    parser.add_argument("--output", default="output/generated_image.png", help="Output file path")
    parser.add_argument("--api-key", required=True, help="Google AI Studio API key")

    args = parser.parse_args()

    success = generate_image_api(
        prompt=args.prompt,
        output_path=args.output,
        api_key=args.api_key
    )

    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
