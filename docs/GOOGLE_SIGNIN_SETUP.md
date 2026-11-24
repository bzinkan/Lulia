# Setting up Sign in with Google for Lulia

**Status (2026-11-22): done.** The project is `lulia-lesson-lab` in the `school-pilot.net` organization, External and In production, with the client `Lulia web`. `lulialessonlab.com` is verified by a TXT record in Route 53, which must stay. Still open: submit brand verification so Google can show Lulia's name and logo. These steps are kept for reference.

Lulia gets its **own Google Cloud project**, created with your SchoolPilot Google account. Do not reuse SchoolPilot's project or client: the name, logo and legal links on Google's sign-in screen belong to the project, so teachers would see SchoolPilot.

Sign-in asks only for name, email and profile. Classroom, Drive and Calendar are not requested.

## What you do in Google Cloud

Sign in at [console.cloud.google.com](https://console.cloud.google.com) with your `school-pilot.net` account.

1. **Create the project.** Project picker > New project > name it `Lulia Lesson Lab`.
2. **Start the consent setup.** Search for **Google Auth Platform** and choose **Get started**.
   - App name: `Lulia Lesson Lab`
   - User support email: an address you read. Google recommends a shared one such as `support@`, because it is shown to users.
   - Audience: **External**. Internal would allow only `school-pilot.net` accounts.
   - Contact email: yours.
3. **Set the scopes.** Data Access > Add or remove scopes. Tick only `openid`, `.../auth/userinfo.email` and `.../auth/userinfo.profile`.
4. **Create the client.** Clients > Create client > **Web application**, named `Lulia web`.
   - Authorized redirect URI: `https://api.lulialessonlab.com/api/v1/auth/google/callback`
   - Authorized JavaScript origins: leave empty.
   - Download the JSON file. It holds a secret, so do not email it or paste it into a chat.
5. **Publish.** Audience > **Publish app**, so it moves from Testing to In production.
6. **Branding** (for Lulia's name and logo on the consent screen):
   - Home page: `https://lulialessonlab.com`
   - Privacy policy: `https://lulialessonlab.com/privacy`
   - Terms: `https://lulialessonlab.com/terms`
   - Authorized domain: `lulialessonlab.com`
   - Google will ask you to verify the domain in [Search Console](https://search.google.com/search-console). Choose the **Domain** property. It gives you a TXT record, and Claude can add that to Route 53.
   - Submit for brand verification once the privacy and terms pages are live.

Sign-in works before brand verification finishes, but Google may not show Lulia's name and logo until it does.

## What happens on the AWS side

1. Merge the pull request and wait for its tests.
2. Apply Terraform (`.\infra\scripts\tf.ps1 plan -out plan.tfplan`, then `apply`). It adds two empty settings and the list of sites people sign in from.
3. Run **Deploy**. Password sign-in keeps working, because the Google settings are still empty.
4. Store the client and make your SchoolPilot address the Super Admin:

   ```powershell
   python infra/scripts/set_google_signin.py --client-json C:\path\to\client_secret.json --super-admin bzinkan@school-pilot.net
   ```

   It prints names only. Delete the downloaded file afterwards.
5. Run **Deploy** again so the API picks up the settings. **From this point production offers Google sign-in, plus email and password when `PASSWORD_SIGNIN_ENABLED` is on** (Phase 65, see `docs/AWS_DEPLOYMENT_PLAN.md`). The Super Admin console is Google-only either way.
6. Open `https://lulialessonlab.com/login` and continue with your SchoolPilot account. You land in the Super Admin.

To go back to password sign-in in an emergency, set `/lulia/prod/GOOGLE_OAUTH_CLIENT_ID` to `unset` and run Deploy.

## How people get in

- Anyone can choose **Sign up with Google** and start right away. They appear under **Sign-ups** in the Super Admin.
- If you ever need to pause new accounts, **Require approval** on that page makes new people wait for you. Existing teachers are not affected. Lulia sends only password reset emails, so tell approved people yourself to sign in again.
- A teacher who already has a password account and signs in with the same verified Google address is linked to it. The password is removed, and its sessions end, unless it was set through a reset email, which proves the teacher reads that address.
