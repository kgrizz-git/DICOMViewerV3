# Code Signing and Notarization Guide for macOS

This guide explains how to code sign and notarize your Radish DICOM Viewer macOS application for distribution outside the Mac App Store. Code signing and notarization are required to avoid Gatekeeper warnings and security issues on macOS 10.15 (Catalina) and later.

**Mac App Store distribution is a separate track** and is not covered here; see [`PREPARE_FOR_DISTRIBUTED_RELEASE.md`](PREPARE_FOR_DISTRIBUTED_RELEASE.md) §2.

**Enrollment status: the maintainer is enrolled in the Apple Developer Program**
(membership paid, 2026-12-04), the **Developer ID Application** certificate is
installed (verified 2026-12-16), and all five signing/notarization repository
secrets are configured (2026-12-18; see **Credentials & CI automation** below).
`.github/workflows/build.yml` signs the app, notarizes and staples the app and
then the DMG, and validates the app inside the mounted DMG before upload;
release builds (tag pushes or manual publish) **fail closed** if the secrets are
missing. The first signed CI rehearsal was verified on 2026-12-19 (run
`50448618484`) and the first signed beta `v0.5.0-beta.2` was published
2026-12-19 (run `50512953655`). The PyInstaller spec
keeps **UPX off on macOS** (`USE_UPX = not IS_DARWIN`) so the layout stays
compatible with signing — see **`RadishDICOMViewer.spec`** and
**`dev-docs/info/PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md`**.

For channel strategy and the Windows-side comparison (Microsoft Store MSIX vs
Authenticode options), see the dated research note
**`dev-docs/info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md`** (2026-12-04).

## Prerequisites

### 1. Apple Developer Account

- **Cost:** $99/year
- **Sign up:** https://developer.apple.com/programs/
- You need a valid Apple ID to enroll
- **Status: enrolled 2026-12-04; Developer ID Application certificate created
  and installed (verified 2026-12-16); repository secrets configured
  2026-12-18; first signed CI rehearsal verified in run `50448618484`
  (2026-12-19); first signed beta `v0.5.0-beta.2` published 2026-12-19
  (run `50512953655`).** See **Credentials & CI automation** below.

### 2. App-Specific Password

You'll need an app-specific password for notarization (not your regular Apple ID password):

1. Go to https://appleid.apple.com/
2. Sign in with your Apple ID
3. Navigate to "App-Specific Passwords"
4. Click "Generate New Password"
5. Save this password securely (you'll need it for notarization)

**Note:** App-specific passwords are required for two-factor authentication accounts.

## Membership, certificate expiry, and notarization lifetime

**Paying the Apple Developer Program fee buys the ability to sign and notarize
new builds; it is not a per-launch subscription for builds already shipped.**
Per Apple's [Developer ID guidance](https://developer.apple.com/help/account/certificates/create-developer-id-certificates/)
and [certificate support](https://developer.apple.com/support/certificates):

- **Membership lapse:** if the Apple Developer Program membership expires, users
  can still download, install, and run apps already signed with a Developer ID
  certificate. An active membership is required again to obtain or renew a
  Developer ID certificate and to submit new notarizations for updates. (Mac App
  Store distribution is a separate track that depends on an active membership.)
- **Certificate expiry vs revocation:** a Developer ID Application signature made
  with a secure timestamp (`codesign --timestamp`, which our workflow always
  uses) remains valid after the certificate's expiration date; Gatekeeper checks
  that the certificate was valid when the app was signed. Revocation is
  different: apps signed with a revoked certificate can no longer be installed
  or launched. Keep the private key and `.p12` safe.
- **Notarization tickets have no subscription expiry:** once Apple issues a
  ticket (online or stapled), the app/DMG keeps its notarized status unless Apple
  revokes the ticket or certificate ([Apple's notarization
  documentation](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)).
  Users do not need your membership to stay active to launch the shipped build.
- **Developer ID provisioning profile (only if used):** a profile used for
  advanced capabilities is evaluated at every app launch and must not expire;
  this app does not embed one. Apps without a provisioning profile are evaluated
  as above.
- **2027 CA change:** Apple's [original Developer ID Certification Authority
  expires on 2027-02-01](https://developer.apple.com/news/?id=w4atic4c). Apps
  already signed with a secure timestamp and notarized keep working ("previously
  signed and notarized Mac software (with a secure timestamp) will keep
  working"). Installer packages (`.pkg`) signed by that old authority stop
  installing after that date and must be re-signed with a certificate from the
  **G2** authority. When creating a certificate, select the **G2 Sub-CA**
  intermediary when prompted: Apple's [replacement
  guidance](https://developer.apple.com/help/account/certificates/replace-developer-id-certificates)
  warns that any other option might issue a certificate from the expiring
  authority. G2-issued Developer ID certificates are valid for one year and must
  be renewed annually. Check the issuer's Organizational Unit (**G2**) in
  Keychain Access, or with `security find-certificate -c "Developer ID
  Application" -p | openssl x509 -noout -issuer`. This project ships a DMG
  containing the `.app`, not a `.pkg`.

## Step 1: Get Your Developer ID Certificate

1. Go to https://developer.apple.com/account/resources/certificates/list
2. Click the "+" button to create a new certificate
3. Select **"Developer ID Application"** (for distribution outside the App Store)
4. Follow the prompts to create and download the certificate
5. Double-click the downloaded `.cer` file to install it in Keychain Access

**Important:** Choose "Developer ID Application" (not "Mac App Distribution" which is for App Store distribution).

## Step 2: Find Your Certificate Name and Team ID

Run this command to list your available certificates:

```bash
security find-identity -v -p codesigning
```

Look for a certificate like:
```
Developer ID Application: Your Name (TEAM_ID)
```

**Note down:**
- The full certificate name (e.g., "Developer ID Application: Your Name (TEAM_ID)")
- Your Team ID (the alphanumeric code in parentheses)

## Step 3: Code Sign the App

Sign your app bundle with the certificate:

```bash
codesign --deep --force --verify --verbose \
  --sign "Developer ID Application: Your Name (TEAM_ID)" \
  --options runtime \
  --timestamp \
  --entitlements scripts/macos/entitlements.plist \
  dist/RadishDICOMViewer.app
```

**Note:** The `--deep` flag is deprecated but still works. For better practice, you might want to sign individual components first, but `--deep` is simpler for PyInstaller apps.

### Entitlements File

The reviewed minimal entitlements file is checked in at
`scripts/macos/entitlements.plist`; the examples use that path from the
repository root. Its contents are:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>com.apple.security.cs.allow-jit</key>
    <true/>
    <key>com.apple.security.cs.allow-unsigned-executable-memory</key>
    <true/>
    <key>com.apple.security.cs.disable-library-validation</key>
    <true/>
</dict>
</plist>
```

Then use:
```bash
codesign --deep --force --verify --verbose \
  --sign "Developer ID Application: Your Name (TEAM_ID)" \
  --options runtime \
  --timestamp \
  --entitlements scripts/macos/entitlements.plist \
  dist/RadishDICOMViewer.app
```

## Step 4: Verify Code Signing

Verify the app is properly signed:

```bash
codesign --verify --verbose dist/RadishDICOMViewer.app
```

Check the signature details:
```bash
codesign -dv --verbose=4 dist/RadishDICOMViewer.app
```

You should see information about the certificate and signature.

## Step 5: Create a ZIP for Notarization

Apple requires a ZIP file (not the .app directly) for notarization:

```bash
cd dist
ditto -c -k --keepParent RadishDICOMViewer.app RadishDICOMViewer.zip
cd ..
```

**Why ZIP?** Apple's notarization service requires a ZIP archive, not the app bundle directly.

## Step 6: Notarize the App

Submit for notarization using `xcrun notarytool` (the modern method):

```bash
xcrun notarytool submit dist/RadishDICOMViewer.zip \
  --apple-id "your@email.com" \
  --team-id "YOUR_TEAM_ID" \
  --password "YOUR_APP_SPECIFIC_PASSWORD" \
  --wait
```

**Parameters:**
- `--apple-id`: Your Apple ID email address
- `--team-id`: Your Team ID (from Step 2)
- `--password`: App-specific password (from Prerequisites)
- `--wait`: Wait for notarization to complete (can take 5-30 minutes)

### Alternative: Submit Without Waiting

If you don't want to wait, submit without `--wait` and get a submission ID:

```bash
xcrun notarytool submit dist/RadishDICOMViewer.zip \
  --apple-id "your@email.com" \
  --team-id "YOUR_TEAM_ID" \
  --password "YOUR_APP_SPECIFIC_PASSWORD"
```

Then check status later:
```bash
xcrun notarytool log SUBMISSION_ID \
  --apple-id "your@email.com" \
  --team-id "YOUR_TEAM_ID" \
  --password "YOUR_APP_SPECIFIC_PASSWORD"
```

**Note:** Notarization typically takes 5-30 minutes. The `--wait` flag will poll until completion.

**Credential options (macOS path):** Apple rejected `altool` uploads on
2023-11-01, so `notarytool` is the supported CLI path. Prefer storing
credentials once as a named **keychain profile** (`xcrun notarytool
store-credentials "notary-ci" --apple-id ... --team-id ...`) instead of passing
the app-specific password on every call; an **App Store Connect API key**
(`.p8` + key id + issuer) also works and is usually the better CI choice.

**No-macOS path (CI systems without a Mac):** Apple documents the **Notary
API**, a REST interface to the same service. Per the [Notary API
overview](https://developer.apple.com/documentation/notaryapi/): "in addition to
interacting with the notary service through Xcode or the notarytool
command-line utility, you can bypass notarytool and interact directly with the
service through its REST API", and it is "helpful for instances where you need
to avoid a macOS dependency when uploading your app to the notary service" (the
[Submitting software over the web](https://developer.apple.com/documentation/notaryapi/submitting-software-for-notarization-over-the-web)
page opens: "Eliminate a dependency on macOS in your notarization workflow").
It authenticates with a JWT signed by an App Store Connect API key, starts a
submission at `appstoreconnect.apple.com/notary/v2/submissions`, uploads to a
returned S3 endpoint, and polls status/logs via the same API. If our CI ever
needs to notarize without a macOS runner, this is the documented route; signing
(Apple's `codesign`) still requires macOS, so the API only removes the
notarization half of the macOS dependency.

## Step 7: Staple the Notarization Ticket

After successful notarization, staple the ticket to your app:

```bash
xcrun stapler staple dist/RadishDICOMViewer.app
```

**Why staple?** Stapling attaches the notarization ticket directly to the app, so it works even when offline.

## Step 8: Verify Notarization

Verify the staple was successful:

```bash
xcrun stapler validate dist/RadishDICOMViewer.app
```

You should see: **"The validate action worked!"**

`stapler validate` contacts Apple's ticket service to compare the stapled ticket with the latest one, so it needs network access even though the stapled app itself launches offline.

## Step 9: Final Verification

Test that everything works with Gatekeeper:

```bash
spctl --assess --verbose --type execute dist/RadishDICOMViewer.app
```

This should return: **"dist/RadishDICOMViewer.app: accepted"**

## Complete Automation Script

Here's a complete script you can save and run (replace the placeholders):

```bash
#!/bin/bash

# Configuration - REPLACE THESE VALUES
CERT_NAME="Developer ID Application: Your Name (TEAM_ID)"
APPLE_ID="your@email.com"
TEAM_ID="YOUR_TEAM_ID"
APP_PASSWORD="YOUR_APP_SPECIFIC_PASSWORD"
APP_PATH="dist/RadishDICOMViewer.app"
ZIP_PATH="dist/RadishDICOMViewer.zip"
ENTITLEMENTS="scripts/macos/entitlements.plist"

echo "========================================="
echo "Code Signing and Notarization Script"
echo "========================================="
echo ""

echo "Step 1: Code signing..."
codesign --deep --force --verify --verbose \
  --sign "$CERT_NAME" \
  --options runtime \
  --timestamp \
  --entitlements "$ENTITLEMENTS" \
  "$APP_PATH"

if [ $? -ne 0 ]; then
    echo "ERROR: Code signing failed!"
    exit 1
fi

echo ""
echo "Step 2: Verifying code signature..."
codesign --verify --verbose "$APP_PATH"

if [ $? -ne 0 ]; then
    echo "ERROR: Code signature verification failed!"
    exit 1
fi

echo ""
echo "Step 3: Creating ZIP for notarization..."
cd dist
rm -f RadishDICOMViewer.zip
ditto -c -k --keepParent RadishDICOMViewer.app RadishDICOMViewer.zip
cd ..

if [ $? -ne 0 ]; then
    echo "ERROR: Failed to create ZIP!"
    exit 1
fi

echo ""
echo "Step 4: Submitting for notarization..."
echo "This may take 5-30 minutes..."
xcrun notarytool submit "$ZIP_PATH" \
  --apple-id "$APPLE_ID" \
  --team-id "$TEAM_ID" \
  --password "$APP_PASSWORD" \
  --wait

if [ $? -ne 0 ]; then
    echo "ERROR: Notarization failed!"
    echo "Check the logs with: xcrun notarytool log <submission-id> ..."
    exit 1
fi

echo ""
echo "Step 5: Stapling notarization ticket..."
xcrun stapler staple "$APP_PATH"

if [ $? -ne 0 ]; then
    echo "ERROR: Stapling failed!"
    exit 1
fi

echo ""
echo "Step 6: Verifying..."
xcrun stapler validate "$APP_PATH"
spctl --assess --verbose --type execute "$APP_PATH"

echo ""
echo "========================================="
echo "Done! Your app is code signed and notarized."
echo "========================================="
```

**To use the script:**

1. Save it as `sign_and_notarize.sh` in your project root
2. Make it executable: `chmod +x sign_and_notarize.sh`
3. Edit the configuration variables at the top
4. Run: `./sign_and_notarize.sh`

## Credentials & CI automation

For a repeatable release, signing and notarization are wired into
`.github/workflows/build.yml` (macOS leg) rather than run by hand. All five
repository secrets are configured (2026-12-18):

1. **Repository secrets** (Settings → Secrets and variables → Actions):
   - `APPLE_CERTIFICATE_P12` — base64 of the exported Developer ID Application `.p12`
   - `APPLE_CERTIFICATE_PASSWORD` — the password set when exporting the `.p12`
   - `APPLE_ID` — the Apple ID email
   - `APPLE_APP_SPECIFIC_PASSWORD` — the app-specific password used by `notarytool`
   - `APPLE_TEAM_ID` — the 10-character Team ID (currently `4L5KZT9954`)
2. The job imports the certificate into a temporary keychain (secret material
   written under `umask 077`), signs the PyInstaller `.app` **inside-out**
   (every Mach-O file first, then framework bundles, then the outer bundle with
   `scripts/macos/entitlements.plist`), and removes the keychain in an
   `always()` cleanup step.
3. It first submits a ZIP of the signed `.app` to `scripts/macos/notarize.sh`
   (`notarytool submit --wait --output-format json`, requiring status
   `Accepted`), **staples the app**, and validates it with `xcrun stapler
   validate` and `spctl --assess --type execute`. It then builds the DMG from
   the stapled app, **signs the DMG itself** (`codesign --force --timestamp`)
   before submitting it to the same helper, staples the DMG, validates it with
   `spctl --assess --type open --context context:primary-signature`, and mounts
   it to confirm the **inner app's** ticket and Gatekeeper assessment. Every
   check is release-blocking and runs before upload.
4. **Missing secrets:** ordinary `workflow_dispatch` runs skip signing with a
   warning; tag pushes and manual publish runs (release builds) fail closed.
5. The entitlements file grants three hardened-runtime exceptions for the
   frozen bundle: `com.apple.security.cs.allow-jit` (JIT/executable-memory
   users such as Qt QML's JavaScript engine),
   `com.apple.security.cs.allow-unsigned-executable-memory` (Python C
   extensions), and `com.apple.security.cs.disable-library-validation`
   (extension modules loaded by the embedded interpreter). Their individual
   necessity has not yet been isolated by a removal test — see the P2
   follow-up in [TO_DO.md](../TO_DO.md) — so keep the file minimal and add an
   entitlement only with a concrete runtime failure as justification.
6. Never commit the certificate, the `.p12` password, or the notarytool
   credentials — secrets live in the repository's encrypted secrets only.

Notarization is automated-signing and malware scanning, not App Review, so a
correct pipeline usually passes in minutes; keep submissions under Apple's
advised ~75 notarizations/day.

## Troubleshooting

### "no identity found" Error

**Problem:** `codesign` can't find your certificate.

**Solutions:**
- Make sure the certificate is installed in Keychain Access
- Use the exact certificate name from `security find-identity -v -p codesigning`
- Check that the certificate hasn't expired
- Make sure you're using "Developer ID Application" (not "Mac App Distribution")

### Notarization Fails

**Problem:** Notarization submission fails or is rejected.

**Solutions:**
- Check the notarization log:
  ```bash
  xcrun notarytool log SUBMISSION_ID \
    --apple-id "your@email.com" \
    --team-id "YOUR_TEAM_ID" \
    --password "YOUR_APP_SPECIFIC_PASSWORD"
  ```
- Common issues:
  - Unsigned binaries inside the app bundle
  - Missing entitlements
  - Hardened runtime issues
  - Invalid bundle identifier
- Make sure all components are properly code signed

### "resource fork, Finder information, or similar detritus" Warning

**Problem:** Warning about resource forks or metadata.

**Solution:** This is usually harmless, but you can clean it:
```bash
xattr -cr dist/RadishDICOMViewer.app
```

Then re-sign and re-notarize.

### Gatekeeper Still Blocks the App

**Problem:** Even after notarization, Gatekeeper still shows warnings.

**Solutions:**
- Make sure you stapled the ticket: `xcrun stapler staple dist/RadishDICOMViewer.app`
- Verify with: `spctl --assess --verbose --type execute dist/RadishDICOMViewer.app`
- Check that notarization actually succeeded (check logs)
- Try clearing Gatekeeper cache: `sudo rm -rf /Library/Caches/com.apple.kext.caches`

### Certificate Expired

**Problem:** Certificate has expired.

**Solution:**
- Go to https://developer.apple.com/account/resources/certificates/list
- Create a new "Developer ID Application" certificate
- Download and install it
- Update your script with the new certificate name

### Wrong Certificate Type

**Problem:** Using "Mac App Distribution" instead of "Developer ID Application".

**Solution:**
- "Mac App Distribution" is for App Store distribution only
- Use "Developer ID Application" for direct distribution outside the App Store

## Important Notes

1. **Notarization Time:** Notarization can take 5-30 minutes. Be patient.

2. **Order Matters:** 
   - Code sign first
   - Then notarize
   - Then staple

3. **ZIP vs App:**
   - Submit the ZIP for notarization
   - Staple the .app bundle

4. **Security:**
   - Keep your app-specific password secure
   - Don't commit passwords to version control
   - Consider using environment variables for sensitive data

5. **Requirements:**
   - Notarization is required for macOS 10.15+ to avoid Gatekeeper warnings
   - Code signing is required before notarization
   - Hardened runtime is required (enabled with `--options runtime`)

6. **Testing:**
   - Test on a clean system without your development environment
   - Test on different macOS versions if possible
   - Verify Gatekeeper acceptance
   - Gatekeeper caches online verdicts, so test an offline first launch (network
     disconnected before mounting the DMG) on a fresh Mac or VM that has never
     assessed or launched the app; an online check on the same machine can warm
     the cache and hide a missing ticket.

7. **Disk images:**
   - Sign the `.dmg` itself (`codesign --force --timestamp --sign "$IDENTITY" MyApp.dmg`)
     before notarizing and stapling it. Gatekeeper checks the downloaded disk
     image's own signature; an unsigned DMG fails `spctl --assess --type open
     --context context:primary-signature` with `source=no usable signature`,
     even when the app inside is signed and notarized.

## Additional Resources

- [Apple Code Signing Guide](https://developer.apple.com/library/archive/documentation/Security/Conceptual/CodeSigningGuide/)
- [Notarization Documentation](https://developer.apple.com/documentation/security/notarizing_macos_software_before_distribution)
- [Hardened Runtime](https://developer.apple.com/documentation/security/hardened_runtime)
- [Entitlements Documentation](https://developer.apple.com/documentation/bundleresources/entitlements)

## Quick Reference Commands

```bash
# Find certificates
security find-identity -v -p codesigning

# Code sign
codesign --deep --force --verify --verbose \
  --sign "Developer ID Application: Your Name (TEAM_ID)" \
  --options runtime \
  --timestamp \
  --entitlements scripts/macos/entitlements.plist \
  dist/RadishDICOMViewer.app

# Verify signature
codesign --verify --verbose dist/RadishDICOMViewer.app

# Create ZIP
ditto -c -k --keepParent dist/RadishDICOMViewer.app dist/RadishDICOMViewer.zip

# Notarize
xcrun notarytool submit dist/RadishDICOMViewer.zip \
  --apple-id "your@email.com" \
  --team-id "YOUR_TEAM_ID" \
  --password "YOUR_APP_SPECIFIC_PASSWORD" \
  --wait

# Staple
xcrun stapler staple dist/RadishDICOMViewer.app

# Verify
xcrun stapler validate dist/RadishDICOMViewer.app
spctl --assess --verbose --type execute dist/RadishDICOMViewer.app
```

