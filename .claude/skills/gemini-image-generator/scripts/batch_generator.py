#!/usr/bin/env python3
"""
Batch image generator - generates multiple images in a single browser session.
Avoids re-login for each image by keeping the browser open.
"""

import os
os.environ['PYTHONUNBUFFERED'] = '1'

import sys
import json
import time
import base64
from pathlib import Path
from patchright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))

from config import (
    STATE_FILE, GEMINI_URL, BROWSER_PROFILE_DIR
)
from browser_utils import BrowserFactory, StealthUtils


def save_cookies(context):
    """Save cookies to state.json for persistence."""
    try:
        cookies = context.cookies()
        state = {"cookies": cookies}
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(STATE_FILE, 'w') as f:
            json.dump(state, f)
        print(f"   → Saved {len(cookies)} cookies to state.json")
    except Exception as e:
        print(f"   → Warning: Could not save cookies: {e}")


def generate_single_image(page, prompt, output_path, timeout=120, context=None):
    """Generate one image using an existing page (no browser restart)."""
    print(f"\n   Prompt: {prompt[:80]}...")
    print(f"   Output: {output_path}")

    # Navigate to new chat
    page.goto(GEMINI_URL, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3000)

    # Check if redirected to sign-in
    if "accounts.google.com" in page.url or "signin" in page.url.lower():
        print("   ⏳ Not authenticated - waiting for manual login (5 min timeout)...")
        print("   ⏳ Please log in to Google in the browser window!")
        page.wait_for_url("**/gemini.google.com/**", timeout=300000)
        page.wait_for_timeout(3000)
        # Save cookies after successful login
        if context:
            save_cookies(context)

    # Find input field
    input_element = None
    for attempt in range(3):
        for selector in [
            'rich-textarea div[contenteditable="true"]',
            'div[contenteditable="true"][aria-label*="prompt"]',
            'div[contenteditable="true"][aria-label*="メッセージ"]',
            'div[contenteditable="true"]',
        ]:
            try:
                if page.locator(selector).count() > 0:
                    el = page.locator(selector).first
                    if el.is_visible():
                        input_element = el
                        break
            except:
                continue
        if input_element:
            break
        page.wait_for_timeout(2000)

    if not input_element:
        print("   ❌ Input field not found")
        return False

    # Activate image tool
    for selector in ['button[aria-label*="画像"]', 'button[aria-label*="image"]']:
        try:
            locator = page.locator(selector)
            if locator.count() > 0:
                for i in range(min(locator.count(), 3)):
                    elem = locator.nth(i)
                    if elem.is_visible():
                        elem.click()
                        page.wait_for_timeout(1000)
                        break
                break
        except:
            continue

    # Close any backdrop
    page.keyboard.press("Escape")
    page.wait_for_timeout(500)

    # Re-find input element after image tool activation (DOM may have changed)
    input_element = None
    for attempt in range(3):
        for selector in [
            'rich-textarea div[contenteditable="true"]',
            'div[contenteditable="true"][aria-label*="prompt"]',
            'div[contenteditable="true"][aria-label*="メッセージ"]',
            'div[contenteditable="true"]',
        ]:
            try:
                if page.locator(selector).count() > 0:
                    el = page.locator(selector).first
                    if el.is_visible():
                        input_element = el
                        break
            except:
                continue
        if input_element:
            break
        page.wait_for_timeout(1000)

    if not input_element:
        print("   ❌ Input field not found after image tool activation")
        return False

    # Type prompt
    try:
        input_element.click(force=True, timeout=5000)
    except:
        try:
            page.keyboard.press("Escape")
            page.wait_for_timeout(300)
            input_element.click(force=True, timeout=5000)
        except:
            print("   ⚠️ Click failed, trying focus via JS")
            input_element.evaluate('el => el.focus()')

    try:
        input_element.fill(prompt)
    except:
        try:
            input_element.evaluate(f'el => el.innerText = {repr(prompt)}')
        except:
            input_element.type(prompt)

    page.wait_for_timeout(500)

    # Send
    send_button = None
    for selector in [
        'button[aria-label*="送信"]', 'button[aria-label*="Send"]',
        'button[aria-label*="submit"]', 'button.send-button',
    ]:
        try:
            locator = page.locator(selector)
            if locator.count() > 0:
                for i in range(locator.count()):
                    btn = locator.nth(i)
                    if btn.is_visible():
                        send_button = btn
                        break
            if send_button:
                break
        except:
            continue

    if send_button:
        send_button.click()
    else:
        input_element.press("Enter")

    page.wait_for_timeout(2000)
    try:
        page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
    except:
        pass

    # Wait for image
    print(f"   → Waiting for image (max {timeout}s)...")
    start_time = time.time()
    last_progress = 0

    while time.time() - start_time < timeout:
        elapsed = int(time.time() - start_time)
        if elapsed >= last_progress + 30:
            last_progress = elapsed
            print(f"      ... {elapsed}s elapsed")

        # Check for generated images
        for selector in [
            'img[src*="lh3.googleusercontent"]',
            'img[src*="googleusercontent"]',
            'img[src*="blob:"]',
            'img[src*="data:image"]',
        ]:
            try:
                locator = page.locator(selector)
                if locator.count() > 0:
                    img = locator.first
                    src = img.get_attribute('src') or ''
                    if 'googleusercontent' in src or src.startswith('blob:') or src.startswith('data:image'):
                        try:
                            img.scroll_into_view_if_needed()
                            page.wait_for_timeout(300)
                        except:
                            pass
                        bbox = img.bounding_box()
                        if bbox and bbox['width'] > 150 and bbox['height'] > 100:
                            print(f"   ✓ Image found! (size: {int(bbox['width'])}x{int(bbox['height'])})")
                            # Download
                            return download_image(page, img, output_path)
            except:
                continue

        # Check for errors
        if elapsed % 5 == 0:
            for error_text in ["画像を生成できません", "生成できませんでした", "申し訳"]:
                try:
                    if page.locator(f'text="{error_text}"').count() > 0:
                        print("   ❌ Gemini declined to generate")
                        return False
                except:
                    pass

        page.wait_for_timeout(1000)

    # Timeout - try screenshot fallback
    print(f"   ❌ Timeout after {timeout}s")
    for selector in ['model-response', '[data-message-id]', 'div[class*="response"]']:
        try:
            resp = page.locator(selector).last
            bbox = resp.bounding_box()
            if bbox and bbox['width'] > 150 and bbox['height'] > 100:
                output_file = Path(output_path)
                output_file.parent.mkdir(parents=True, exist_ok=True)
                resp.screenshot(path=output_path)
                print(f"   ✓ Saved via screenshot: {output_path}")
                return True
        except:
            continue

    return False


def download_image(page, img_element, output_path):
    """Download image from element."""
    try:
        src = img_element.get_attribute("src")
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        if src.startswith("data:"):
            img_data = src.split(",")[1]
            output_file.write_bytes(base64.b64decode(img_data))
        elif src.startswith("http"):
            response = page.request.get(src)
            output_file.write_bytes(response.body())
        else:
            img_element.screenshot(path=output_path)

        print(f"   ✓ Saved: {output_path}")
        return True
    except Exception as e:
        print(f"   ❌ Download failed: {e}")
        try:
            img_element.screenshot(path=output_path)
            print(f"   ✓ Saved via screenshot: {output_path}")
            return True
        except:
            return False


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", required=True, help="JSON file with jobs list")
    parser.add_argument("--show-browser", action="store_true")
    args = parser.parse_args()

    with open(args.jobs, 'r') as f:
        jobs = json.load(f)

    print(f"🎨 Batch generating {len(jobs)} images in single session")

    playwright = sync_playwright().start()
    context = BrowserFactory.launch_persistent_context(
        playwright, headless=not args.show_browser
    )
    page = context.pages[0] if context.pages else context.new_page()

    results = []
    for i, job in enumerate(jobs):
        # Skip already generated images
        if os.path.exists(job['output']):
            print(f"\n[{i+1}/{len(jobs)}] {job['name']} - already exists, skipping")
            results.append({'name': job['name'], 'success': True})
            continue

        print(f"\n{'='*60}")
        print(f"[{i+1}/{len(jobs)}] {job['name']}")
        print(f"{'='*60}")

        success = False
        for retry in range(3):
            try:
                success = generate_single_image(
                    page, job['prompt'], job['output'], timeout=job.get('timeout', 120),
                    context=context
                )
                if success:
                    break
            except Exception as e:
                print(f"   ⚠️ Error (attempt {retry+1}/3): {e}")
                if "INTERNET_DISCONNECTED" in str(e) or "ERR_CONNECTION" in str(e):
                    print(f"   → Waiting 30s for network recovery...")
                    time.sleep(30)
                    try:
                        page.goto(GEMINI_URL, wait_until="domcontentloaded", timeout=30000)
                    except:
                        print(f"   → Reconnecting browser...")
                        try:
                            context.close()
                        except:
                            pass
                        context = BrowserFactory.launch_persistent_context(
                            playwright, headless=not args.show_browser
                        )
                        page = context.pages[0] if context.pages else context.new_page()
                else:
                    time.sleep(5)

        results.append({'name': job['name'], 'success': success})

        if success:
            # Save cookies after each successful generation
            save_cookies(context)
            # Small delay between successful generations
            page.wait_for_timeout(2000)

    context.close()
    playwright.stop()

    # Summary
    print(f"\n{'='*60}")
    print("Summary:")
    for r in results:
        status = "✓" if r['success'] else "❌"
        print(f"  {status} {r['name']}")

    success_count = sum(1 for r in results if r['success'])
    print(f"\n  {success_count}/{len(results)} succeeded")
    return 0 if success_count == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
