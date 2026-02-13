#!/usr/bin/env python3
"""
Generate images using Gemini API (Imagen model)
"""

from google import genai
from google.genai import types
import sys
import os
import base64

# Configure API
API_KEY = "AIzaSyC05GlcyY4Wo6x-ZTZo7O3B2n-X5SzXa3E"

def generate_image(prompt: str, output_path: str):
    """Generate image using Imagen model"""
    print(f"🎨 Generating image with prompt: '{prompt[:50]}...'")
    print(f"   Output: {output_path}")

    try:
        client = genai.Client(api_key=API_KEY)

        # Use gemini-2.0-flash for better Japanese text handling
        response = client.models.generate_content(
            model="gemini-2.0-flash-exp-image-generation",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE", "TEXT"],
            )
        )

        # Extract image from response parts
        if response.candidates and response.candidates[0].content.parts:
            for part in response.candidates[0].content.parts:
                if hasattr(part, 'inline_data') and part.inline_data:
                    # Ensure output directory exists
                    os.makedirs(os.path.dirname(output_path), exist_ok=True)

                    # Save image bytes directly
                    with open(output_path, "wb") as f:
                        f.write(part.inline_data.data)

                    print(f"✅ Image saved to: {output_path}")
                    return True

        print("❌ No images generated in response")
        print(f"Response: {response}")
        return False

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python api_image_gen.py <prompt> <output_path>")
        sys.exit(1)

    prompt = sys.argv[1]
    output_path = sys.argv[2]

    success = generate_image(prompt, output_path)
    sys.exit(0 if success else 1)
