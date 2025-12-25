# Gmail & Google Calendar Setup Guide for Lyla

This guide will help you set up Gmail and Google Calendar integration with OAuth 2.0 for Lyla.

## Overview

Lyla supports two Google accounts (Work + Personal). Each account needs separate OAuth credentials.

## Prerequisites

- A Google account (you'll need to repeat these steps for each account you want to add)
- Access to Google Cloud Console

## Step 1: Create Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Click "Select a project" → "New Project"
3. Name it something like "Lyla Personal Assistant"
4. Click "Create"

## Step 2: Enable APIs

1. In your project, go to "APIs & Services" → "Library"
2. Search for and enable these APIs:
   - **Gmail API**
   - **Google Calendar API**

## Step 3: Configure OAuth Consent Screen

1. Go to "APIs & Services" → "OAuth consent screen"
2. Select "External" (unless you have a Google Workspace)
3. Click "Create"

### Fill in the form:

- **App name**: Lyla Personal Assistant
- **User support email**: Your email
- **Developer contact information**: Your email
- Click "Save and Continue"

### Scopes:

1. Click "Add or Remove Scopes"
2. Add these scopes:
   - `https://www.googleapis.com/auth/gmail.readonly`
   - `https://www.googleapis.com/auth/calendar.readonly`
3. Click "Update" → "Save and Continue"

### Test Users:

1. Click "Add Users"
2. Add your email address (and any other accounts you want to use)
3. Click "Save and Continue"

## Step 4: Create OAuth Credentials

1. Go to "APIs & Services" → "Credentials"
2. Click "Create Credentials" → "OAuth client ID"
3. Application type: **Desktop app**
4. Name: "Lyla Desktop Client"
5. Click "Create"
6. **Download the JSON file** (this is important!)

## Step 5: Save Credentials

1. Rename the downloaded JSON file to `google_oauth.json`
2. Move it to: `/home/james/projs/lyla/credentials/google_oauth.json`

```bash
# Create credentials directory if it doesn't exist
mkdir -p /home/james/projs/lyla/credentials

# Move your downloaded file
mv ~/Downloads/client_secret_*.json /home/james/projs/lyla/credentials/google_oauth.json
```

## Step 6: Authenticate Your Accounts

Now you'll authenticate each account. The backend will open a browser window for OAuth.

### For Account 1 (Work):

```bash
cd /home/james/projs/lyla/backend
./venv/bin/python -c "
from main import get_gmail_service, get_calendar_service
print('Authenticating Gmail for wastrilith@gmail.com...')
get_gmail_service('wastrilith@gmail.com')
print('Authenticating Calendar for wastrilith@gmail.com...')
get_calendar_service('wastrilith@gmail.com')
print('Account 1 setup complete!')
"
```

### For Account 2 (Personal):

```bash
cd /home/james/projs/lyla/backend
./venv/bin/python -c "
from main import get_gmail_service, get_calendar_service
print('Authenticating Gmail for james@01webdevelopment.com...')
get_gmail_service('james@01webdevelopment.com')
print('Authenticating Calendar for james@01webdevelopment.com...')
get_calendar_service('james@01webdevelopment.com')
print('Account 2 setup complete!')
"
```

### What happens during authentication:

1. A browser window will open
2. Select your Google account
3. You'll see a warning "Google hasn't verified this app" - click "Advanced" → "Go to Lyla Personal Assistant (unsafe)"
4. Grant permissions for Gmail (read-only) and Calendar (read-only)
5. The tokens will be saved automatically

## Step 7: Verify Setup

After authentication, you should have these files:

```
/home/james/projs/lyla/credentials/
├── google_oauth.json               # Your OAuth credentials
├── gmail_token_account1.json       # Gmail token for account1
├── gmail_token_james@01webdevelopment.com.json       # Gmail token for james@01webdevelopment.com
├── calendar_token_account1.json    # Calendar token for account1
└── calendar_token_account2.json    # Calendar token for account2
```

Test that it works:

```bash
# Test account1 emails
curl http://localhost:8001/api/emails/account1

# Test account2 emails
curl http://localhost:8001/api/emails/account2

# Test account1 calendar
curl http://localhost:8001/api/calendar/account1

# Test account2 calendar
curl http://localhost:8001/api/calendar/account2
```

## Troubleshooting

### "OAuth credentials not found"

- Make sure `google_oauth.json` is in the `credentials/` directory
- Check the file path matches exactly

### "Invalid credentials" or "Token expired"

- Delete the token files and re-authenticate:
  ```bash
  rm /home/james/projs/lyla/credentials/*_token_*.json
  # Then run the authentication steps again
  ```

### "Access blocked: This app is not verified"

- Click "Advanced" → "Go to Lyla Personal Assistant (unsafe)"
- This is normal for personal apps not published to the Google Marketplace

### "Error 403: Access forbidden"

- Make sure you added your email as a test user in the OAuth consent screen
- Make sure you enabled both Gmail API and Calendar API

## Security Notes

- The `google_oauth.json` file contains your OAuth client credentials
- The token files contain refresh tokens that allow access to your accounts
- **Never commit these files to git** (they're in `.gitignore`)
- Tokens are stored locally and only used to access your own data
- The app only requests read-only access to Gmail and Calendar

## Refresh Tokens

- Access tokens expire after 1 hour
- Refresh tokens are used to get new access tokens automatically
- The backend handles token refresh automatically
- If you revoke access, you'll need to re-authenticate

## Revoking Access

If you want to revoke Lyla's access:

1. Go to [Google Account Permissions](https://myaccount.google.com/permissions)
2. Find "Lyla Personal Assistant"
3. Click "Remove Access"
4. Delete the token files locally

## Adding More Accounts

To add a third account:

1. Update the backend code to support `account3`
2. Run the authentication script with `account3`
3. Update the frontend to fetch from all three accounts

## API Rate Limits

- Gmail API: 1 billion quota units/day (reading emails uses very few)
- Calendar API: 1 million queries/day
- Weather API: 1000 calls/day (we cache for 1 hour to stay well below this)

For normal personal use, you'll never hit these limits.
