import os
import time
from playwright.sync_api import sync_playwright

def capture_taste_frontend():
    os.makedirs('tmp/taste_screenshots', exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1440, 'height': 900})
        page = context.new_page()

        # 1. Landing Page (Dark Mode)
        print("[*] Loading http://127.0.0.1:5176/#/landing (Dark Mode)...")
        page.goto('http://127.0.0.1:5176/#/landing')
        page.wait_for_load_state('networkidle')
        time.sleep(1)
        page.screenshot(path='tmp/taste_screenshots/01_landing_dark.png', full_page=True)
        print("[+] Saved tmp/taste_screenshots/01_landing_dark.png")

        # 2. Landing Page (Light Mode)
        print("[*] Toggling to Light Mode on Landing Page...")
        toggle = page.query_selector('.theme-toggle')
        if toggle:
            toggle.click()
            time.sleep(1)
            page.screenshot(path='tmp/taste_screenshots/02_landing_light.png', full_page=True)
            print("[+] Saved tmp/taste_screenshots/02_landing_light.png")
            # Switch back to dark mode
            toggle.click()
            time.sleep(0.5)

        # 3. Login Page
        print("[*] Loading http://127.0.0.1:5176/#/login...")
        page.goto('http://127.0.0.1:5176/#/login')
        page.wait_for_load_state('networkidle')
        time.sleep(1)
        page.screenshot(path='tmp/taste_screenshots/03_login_page.png', full_page=True)
        print("[+] Saved tmp/taste_screenshots/03_login_page.png")

        # 4. Perform Login
        print("[*] Logging in...")
        page.wait_for_selector('#login-identity').fill('dummy_user')
        page.wait_for_selector('#login-password').fill('password123')
        page.wait_for_selector('#login-submit').click()
        time.sleep(2.5)
        page.wait_for_load_state('networkidle')

        # 5. Dashboard (Dark Mode)
        print("[*] Dashboard loaded at:", page.url)
        page.screenshot(path='tmp/taste_screenshots/04_dashboard_dark.png', full_page=True)
        print("[+] Saved tmp/taste_screenshots/04_dashboard_dark.png")

        # 6. Dashboard (Light Mode)
        toggle_dash = page.query_selector('.theme-toggle')
        if toggle_dash:
            toggle_dash.click()
            time.sleep(1)
            page.screenshot(path='tmp/taste_screenshots/05_dashboard_light.png', full_page=True)
            print("[+] Saved tmp/taste_screenshots/05_dashboard_light.png")
            toggle_dash.click()
            time.sleep(0.5)

        # 7. User Pill Dropdown
        print("[*] Opening user menu dropdown...")
        user_menu = page.wait_for_selector('#user-menu-button', timeout=5000)
        user_menu.click()
        time.sleep(1)
        page.screenshot(path='tmp/taste_screenshots/06_user_dropdown.png')
        print("[+] Saved tmp/taste_screenshots/06_user_dropdown.png")

        # 8. Profile Page
        print("[*] Navigating to Profile Page...")
        profile_link = page.wait_for_selector('#menu-profile-details', timeout=5000)
        profile_link.click()
        time.sleep(2)
        page.wait_for_load_state('networkidle')
        page.screenshot(path='tmp/taste_screenshots/07_profile_page.png', full_page=True)
        print("[+] Saved tmp/taste_screenshots/07_profile_page.png")

        browser.close()
        print("\n[SUCCESS] All screenshots captured successfully!")

if __name__ == '__main__':
    capture_taste_frontend()
