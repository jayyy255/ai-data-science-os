import os
import time
from playwright.sync_api import sync_playwright

def run_feature_verification():
    os.makedirs('tmp/screenshots', exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1440, 'height': 900})
        page = context.new_page()

        print("[1] Navigating to http://127.0.0.1:5176/#/landing...")
        page.goto('http://127.0.0.1:5176/#/landing')
        page.wait_for_load_state('networkidle')
        time.sleep(1)

        # 1. Landing Page Dark Mode
        page.screenshot(path='tmp/screenshots/feat_01_landing_dark.png', full_page=True)
        print("[*] Captured tmp/screenshots/feat_01_landing_dark.png")

        # 2. Toggle Theme on Landing Page -> Light Mode
        theme_toggle = page.query_selector('.theme-toggle')
        if theme_toggle:
            theme_toggle.click()
            time.sleep(1)
            page.screenshot(path='tmp/screenshots/feat_02_landing_light.png', full_page=True)
            print("[*] Captured tmp/screenshots/feat_02_landing_light.png")
            # Switch back to dark for consistency or keep
            theme_toggle.click()
            time.sleep(1)

        # 3. Navigate to Login
        print("[2] Navigating to http://127.0.0.1:5176/#/login...")
        page.goto('http://127.0.0.1:5176/#/login')
        page.wait_for_load_state('networkidle')
        time.sleep(1)

        # 4. Perform Login
        identity_input = page.wait_for_selector('#login-identity', timeout=5000)
        password_input = page.wait_for_selector('#login-password', timeout=5000)
        submit_btn = page.wait_for_selector('#login-submit', timeout=5000)

        identity_input.fill('dummy_user')
        password_input.fill('password123')
        submit_btn.click()

        time.sleep(3)
        page.wait_for_load_state('networkidle')
        print(f"[*] Navigated to {page.url}")

        # 5. Check Navbar for cluster and status divs
        cluster_div = page.query_selector('text="Cluster us-east-4 // Isolated"')
        status_div = page.query_selector('a[href*="/settings"]:has-text("Status")')
        print(f"[*] Cluster div present? {cluster_div is not None} (Expected: False)")
        print(f"[*] Status div present? {status_div is not None} (Expected: False)")

        # 6. Click User Pill to open Dropdown
        user_menu_btn = page.wait_for_selector('#user-menu-button', timeout=5000)
        print("[*] Found user menu button, clicking...")
        user_menu_btn.click()
        time.sleep(1)

        menu_profile = page.query_selector('#menu-profile-details')
        menu_logout = page.query_selector('#menu-logout-button')
        print(f"[*] Profile Details in dropdown? {menu_profile is not None}")
        print(f"[*] Logout in dropdown? {menu_logout is not None}")
        page.screenshot(path='tmp/screenshots/feat_03_user_dropdown.png')
        print("[*] Captured tmp/screenshots/feat_03_user_dropdown.png")

        # 7. Click Profile Details in Dropdown
        print("[3] Clicking Profile Details...")
        menu_profile.click()
        time.sleep(2)
        page.wait_for_load_state('networkidle')
        print(f"[*] Now at: {page.url}")
        page.screenshot(path='tmp/screenshots/feat_04_profile_page.png', full_page=True)
        print("[*] Captured tmp/screenshots/feat_04_profile_page.png")

        # 8. Test Edit Details Button on Profile Page
        print("[4] Testing Edit Details on Profile Page...")
        edit_btn = page.wait_for_selector('button:has-text("Edit Details")', timeout=5000)
        edit_btn.click()
        time.sleep(1)

        # Update Full Name
        name_input = page.query_selector('input[placeholder*="Jane Doe"]')
        if name_input:
            name_input.fill('Dr. Alex Vance, Senior Principal DS')
            time.sleep(0.5)

        save_btn = page.wait_for_selector('button:has-text("Save Changes")', timeout=5000)
        save_btn.click()
        time.sleep(2)

        page.screenshot(path='tmp/screenshots/feat_05_profile_edited.png', full_page=True)
        print("[*] Captured tmp/screenshots/feat_05_profile_edited.png")

        # 9. Test Logout Confirmation Modal
        print("[5] Testing Logout Confirmation Popup...")
        user_menu_btn = page.wait_for_selector('#user-menu-button', timeout=5000)
        user_menu_btn.click()
        time.sleep(1)

        menu_logout = page.wait_for_selector('#menu-logout-button', timeout=5000)
        menu_logout.click()
        time.sleep(1)

        # Check modal is visible
        modal_header = page.query_selector('h3:has-text("Confirm Logout")')
        print(f"[*] Confirm Logout modal visible? {modal_header is not None}")
        page.screenshot(path='tmp/screenshots/feat_06_logout_modal.png')
        print("[*] Captured tmp/screenshots/feat_06_logout_modal.png")

        # Test Cancel button
        cancel_btn = page.query_selector('#cancel-logout-button')
        if cancel_btn:
            print("[*] Testing Cancel button...")
            cancel_btn.click()
            time.sleep(1)
            modal_after_cancel = page.query_selector('h3:has-text("Confirm Logout")')
            print(f"[*] Modal dismissed after Cancel? {modal_after_cancel is None}")

        # Open again and confirm logout
        user_menu_btn.click()
        time.sleep(0.5)
        page.wait_for_selector('#menu-logout-button', timeout=5000).click()
        time.sleep(0.5)

        confirm_btn = page.wait_for_selector('#confirm-logout-button', timeout=5000)
        print("[*] Clicking Confirm Logout button...")
        confirm_btn.click()
        time.sleep(2)
        page.wait_for_load_state('networkidle')
        print(f"[*] Post-logout URL: {page.url}")
        page.screenshot(path='tmp/screenshots/feat_07_post_logout.png')
        print("[*] Captured tmp/screenshots/feat_07_post_logout.png")

        browser.close()
        print("\n[SUCCESS] All UI verification steps executed cleanly!")

if __name__ == '__main__':
    run_feature_verification()
