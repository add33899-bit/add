#!/usr/bin/env python3
"""
Batch image generator from JSON prompt file.
Generates multiple images from prompts defined in a JSON file.
"""

import sys
import json
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from image_generator import generate_image, check_authenticated

def load_prompts_from_json(json_path: str) -> list:
    """Load prompts from JSON file."""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Batch generate images from JSON")
    parser.add_argument("--input", required=True, help="Input JSON file with prompts")
    parser.add_argument("--output-dir", required=True, help="Output directory for images")
    parser.add_argument("--show-browser", action="store_true", help="Show browser window")
    parser.add_argument("--timeout", type=int, default=180, help="Timeout per image (seconds)")
    parser.add_argument("--start-from", type=int, default=1, help="Start from image number")
    args = parser.parse_args()

    # Check auth
    if not check_authenticated():
        print("❌ Not authenticated. Run: python scripts/run.py auth_manager.py setup")
        return 1

    # Parse prompts
    prompts = load_prompts_from_json(args.input)
    print(f"📋 Found {len(prompts)} prompts to generate")

    # Create output directory
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Generate images
    success_count = 0
    fail_count = 0

    for i, item in enumerate(prompts, 1):
        if i < args.start_from:
            print(f"⏭️  Skipping {i}/{len(prompts)}: {item['name']}")
            continue

        print(f"\n{'='*60}")
        print(f"🖼️  Generating {i}/{len(prompts)}: {item['name']}")
        print(f"   ID: {item['id']}")
        print(f"   Type: {item['type']}")
        print(f"   Time: {item['startTime']}s - {item['endTime']}s")
        print(f"{'='*60}")

        # Generate filename from timing and name
        start_s = int(item['startTime'])
        end_s = int(item['endTime'])
        filename = f"{start_s:03d}s-{end_s:03d}s_{item['name']}.png"
        output_path = output_dir / filename

        # Skip if already exists
        if output_path.exists():
            print(f"   ⏭️  Already exists, skipping")
            success_count += 1
            continue

        success = generate_image(
            prompt=item['prompt'],
            output_path=str(output_path),
            show_browser=args.show_browser,
            timeout=args.timeout
        )

        if success:
            success_count += 1
            print(f"   ✅ Success: {filename}")
        else:
            fail_count += 1
            print(f"   ❌ Failed: {filename}")

        # Wait between generations to avoid rate limiting
        if i < len(prompts):
            print("   ⏳ Waiting 5 seconds before next generation...")
            time.sleep(5)

    print(f"\n{'='*60}")
    print(f"📊 Results: {success_count} success, {fail_count} failed")
    print(f"{'='*60}")

    return 0 if fail_count == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
