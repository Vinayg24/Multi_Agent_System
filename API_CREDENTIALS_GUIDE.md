# API Credentials Guide - HelloHospital AI Platform

This guide provides step-by-step instructions for obtaining and configuring API credentials for all integrated platforms.

## Table of Contents

1. [LinkedIn](#linkedin)
2. [Instagram](#instagram)
3. [Facebook](#facebook)
4. [Twitter/X](#twitterx)
5. [Google Drive](#google-drive)
6. [AI APIs](#ai-apis)
7. [Testing Credentials](#testing-credentials)

---

## LinkedIn

### Required Credentials

- `LINKEDIN_CLIENT_ID`
- `LINKEDIN_CLIENT_SECRET`
- `LINKEDIN_ACCESS_TOKEN`
- `LINKEDIN_ORGANIZATION_ID`

### Step-by-Step Setup

1. **Create LinkedIn Developer Account**
   - Go to https://www.linkedin.com/developers/
   - Sign in with your LinkedIn account
   - Click "Create App"

2. **Configure Application**
   - Fill in application details:
     - App Name: "HelloHospital AI Platform"
     - Description: "AI-powered healthcare content automation"
     - Website URL: `http://localhost:3000`
     - Privacy Policy URL: Your privacy policy URL
     - Contact Email: Your email

3. **Configure Products**
   - Add "Share on LinkedIn" and "Sign In with LinkedIn" products
   - Set OAuth 2.0 Redirect URLs:
     - `http://localhost:3000/auth/linkedin/callback`
     - `http://localhost:3000/settings`

4. **Get Credentials**
   - Navigate to "Auth" tab
   - Copy Client ID and Client Secret
   - These are your `LINKEDIN_CLIENT_ID` and `LINKEDIN_CLIENT_SECRET`

5. **Generate Access Token**
   - Use OAuth 2.0 flow or LinkedIn's API Explorer
   - For testing, use: https://developer.linkedin.com/docs/oauth2
   - Copy the access token as `LINKEDIN_ACCESS_TOKEN`

6. **Get Organization ID**
   - Go to your LinkedIn Company Page
   - The Organization ID is in the URL: `https://www.linkedin.com/company/{ORGANIZATION_ID}/`
   - Copy this as `LINKEDIN_ORGANIZATION_ID`

### Permissions Required

- `w_member_social` - Share content
- `r_organization_social` - Read organization posts
- `r_liteprofile` - Read profile

### Testing

```bash
curl -X POST http://localhost:8000/api/v1/platforms/test/linkedin \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

---

## Instagram

### Required Credentials

- `INSTAGRAM_USER_ID`
- `INSTAGRAM_ACCESS_TOKEN`
- `INSTAGRAM_BUSINESS_ACCOUNT_ID`

### Step-by-Step Setup

1. **Create Facebook Developer Account**
   - Go to https://developers.facebook.com/
   - Sign in with your Facebook account
   - Create a new app

2. **Configure Instagram Basic Display**
   - In App Dashboard, add "Instagram Basic Display" product
   - Set Valid OAuth Redirect URIs:
     - `http://localhost:3000/auth/instagram/callback`

3. **Generate Access Token**
   - Go to Instagram Basic Display > Generate Token
   - Click "Generate Token"
   - Log in with your Instagram account
   - Copy the access token as `INSTAGRAM_ACCESS_TOKEN`

4. **Get User ID**
   - The token generation page will show your User ID
   - Copy this as `INSTAGRAM_USER_ID`

5. **Convert to Business Account**
   - For full API access, convert to Instagram Business Account
   - Link to a Facebook Page
   - Use Instagram Graph API to get Business Account ID:
     ```bash
     curl "https://graph.facebook.com/v18.0/me?fields=instagram_business_account&access_token=YOUR_ACCESS_TOKEN"
     ```
   - Copy the `instagram_business_account.id` as `INSTAGRAM_BUSINESS_ACCOUNT_ID`

### Permissions Required

- `instagram_basic` - Basic profile access
- `instagram_content_publish` - Publish content (requires Business Account)
- `instagram_manage_insights` - Access insights

### Testing

```bash
curl -X POST http://localhost:8000/api/v1/platforms/test/instagram \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

---

## Facebook

### Required Credentials

- `FACEBOOK_PAGE_ID`
- `FACEBOOK_ACCESS_TOKEN`
- `FACEBOOK_APP_ID`
- `FACEBOOK_APP_SECRET`

### Step-by-Step Setup

1. **Create Facebook Developer Account**
   - Go to https://developers.facebook.com/
   - Sign in with your Facebook account
   - Create a new app

2. **Configure Application**
   - Select app type: "Business"
   - Fill in app details
   - Add "Page Public Access" product

3. **Get App Credentials**
   - Go to Settings > Basic
   - Copy App ID as `FACEBOOK_APP_ID`
   - Copy App Secret as `FACEBOOK_APP_SECRET`

4. **Generate Page Access Token**
   - Go to Tools & Support > Graph API Explorer
   - Select your app
   - Select "Get Page Access Token"
   - Select your page
   - Request permissions:
     - `pages_read_engagement`
     - `pages_manage_posts`
     - `pages_manage_engagement`
   - Copy the generated token as `FACEBOOK_ACCESS_TOKEN`

5. **Get Page ID**
   - Go to your Facebook Page
   - The Page ID is in the URL: `https://www.facebook.com/{PAGE_NAME}/about`
   - Or use Graph API:
     ```bash
     curl "https://graph.facebook.com/v18.0/me/accounts?access_token=YOUR_ACCESS_TOKEN"
     ```
   - Copy the page ID as `FACEBOOK_PAGE_ID`

### Permissions Required

- `pages_read_engagement` - Read page engagement
- `pages_manage_posts` - Create and manage posts
- `pages_manage_engagement` - Manage engagement

### Testing

```bash
curl -X POST http://localhost:8000/api/v1/platforms/test/facebook \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

---

## Twitter/X

### Required Credentials

- `TWITTER_API_KEY`
- `TWITTER_API_SECRET`
- `TWITTER_ACCESS_TOKEN`
- `TWITTER_ACCESS_TOKEN_SECRET`
- `TWITTER_BEARER_TOKEN`

### Step-by-Step Setup

1. **Create Twitter Developer Account**
   - Go to https://developer.twitter.com/
   - Sign in with your Twitter account
   - Apply for developer access

2. **Create Project and App**
   - Create a new project
   - Create an app within the project
   - Fill in app details

3. **Configure App Permissions**
   - Set permissions to "Read and Write"
   - Add callback URL: `http://localhost:3000/auth/twitter/callback`

4. **Generate API Keys**
   - Go to Keys and Tokens tab
   - Generate API Key and Secret
   - Copy as `TWITTER_API_KEY` and `TWITTER_API_SECRET`

5. **Generate Access Tokens**
   - Generate Access Token and Secret
   - Copy as `TWITTER_ACCESS_TOKEN` and `TWITTER_ACCESS_TOKEN_SECRET`

6. **Generate Bearer Token**
   - Generate Bearer Token for API v2
   - Copy as `TWITTER_BEARER_TOKEN`

### Permissions Required

- Read and Write
- Tweet creation
- Media upload

### Testing

```bash
curl -X POST http://localhost:8000/api/v1/platforms/test/twitter \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

---

## Google Drive

### Required Credentials

- `GOOGLE_DRIVE_CREDENTIALS` (JSON format)
- `GOOGLE_DRIVE_FOLDER_ID`

### Step-by-Step Setup

1. **Create Google Cloud Project**
   - Go to https://console.cloud.google.com/
   - Create a new project

2. **Enable Drive API**
   - Go to APIs & Services > Library
   - Search for "Google Drive API"
   - Click "Enable"

3. **Configure OAuth Consent Screen**
   - Go to APIs & Services > OAuth consent screen
   - Select "External" user type
   - Fill in app details
   - Add test users (your email)

4. **Create OAuth Credentials**
   - Go to APIs & Services > Credentials
   - Click "Create Credentials" > "OAuth client ID"
   - Application type: "Web application"
   - Authorized redirect URIs:
     - `http://localhost:3000/auth/google/callback`
   - Download the JSON file

5. **Convert JSON to String**
   - The downloaded JSON file contains your credentials
   - Convert the entire JSON content to a single line string
   - Set this as `GOOGLE_DRIVE_CREDENTIALS` in your .env file

6. **Get Folder ID**
   - Create a folder in Google Drive
   - Open the folder
   - The Folder ID is in the URL: `https://drive.google.com/drive/folders/{FOLDER_ID}`
   - Copy this as `GOOGLE_DRIVE_FOLDER_ID`

### Scopes Required

- `https://www.googleapis.com/auth/drive.file` - Access to files created by the app
- `https://www.googleapis.com/auth/drive.metadata.readonly` - Read metadata

### Testing

```bash
curl -X POST http://localhost:8000/api/v1/platforms/test/google_drive \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

---

## AI APIs

### OpenAI

**Required:** `OPENAI_API_KEY`

1. Go to https://platform.openai.com/
2. Sign in or create account
3. Go to API Keys section
4. Create new API key
5. Copy as `OPENAI_API_KEY`

### Anthropic

**Required:** `ANTHROPIC_API_KEY`

1. Go to https://console.anthropic.com/
2. Sign in or create account
3. Go to API Keys section
4. Create new API key
5. Copy as `ANTHROPIC_API_KEY`

### Google AI

**Required:** `GOOGLE_API_KEY`

1. Go to https://makersuite.google.com/
2. Sign in with Google account
3. Go to API Keys section
4. Create new API key
5. Copy as `GOOGLE_API_KEY`

### Groq

**Required:** `GROQ_API_KEY`

1. Go to https://console.groq.com/
2. Sign in or create account
3. Go to API Keys section
4. Create new API key
5. Copy as `GROQ_API_KEY`

---

## Testing Credentials

### Using the Platform Test Endpoints

The platform provides test endpoints to verify your credentials:

1. **Login to get JWT token**
   ```bash
   curl -X POST http://localhost:8000/api/v1/auth/login \
     -H "Content-Type: application/json" \
     -d '{"email": "admin@test.com", "password": "Admin@123456"}'
   ```

2. **Get all platform credentials status**
   ```bash
   curl http://localhost:8000/api/v1/platforms/credentials \
     -H "Authorization: Bearer YOUR_JWT_TOKEN"
   ```

3. **Test specific platform**
   ```bash
   curl -X POST http://localhost:8000/api/v1/platforms/test/linkedin \
     -H "Authorization: Bearer YOUR_JWT_TOKEN"
   ```

### Using the Frontend Settings Page

1. Login to the application at http://localhost:3000
2. Navigate to Settings
3. Go to Social Platforms tab
4. Click "Test Connection" for each platform
5. Status will show success or error message

---

## Environment Configuration

Update your `.env` file with the obtained credentials:

```env
# LinkedIn
LINKEDIN_CLIENT_ID=your-linkedin-client-id
LINKEDIN_CLIENT_SECRET=your-linkedin-client-secret
LINKEDIN_ACCESS_TOKEN=your-linkedin-access-token
LINKEDIN_ORGANIZATION_ID=your-linkedin-organization-id

# Instagram
INSTAGRAM_USER_ID=your-instagram-user-id
INSTAGRAM_ACCESS_TOKEN=your-instagram-access-token
INSTAGRAM_BUSINESS_ACCOUNT_ID=your-instagram-business-account-id

# Facebook
FACEBOOK_PAGE_ID=your-facebook-page-id
FACEBOOK_ACCESS_TOKEN=your-facebook-access-token
FACEBOOK_APP_ID=your-facebook-app-id
FACEBOOK_APP_SECRET=your-facebook-app-secret

# Twitter
TWITTER_API_KEY=your-twitter-api-key
TWITTER_API_SECRET=your-twitter-api-secret
TWITTER_ACCESS_TOKEN=your-twitter-access-token
TWITTER_ACCESS_TOKEN_SECRET=your-twitter-access-token-secret
TWITTER_BEARER_TOKEN=your-twitter-bearer-token

# Google Drive
GOOGLE_DRIVE_CREDENTIALS='{"type":"service_account","project_id":"..."}'
GOOGLE_DRIVE_FOLDER_ID=your-google-drive-folder-id

# AI APIs
OPENAI_API_KEY=sk-your-openai-api-key
ANTHROPIC_API_KEY=sk-your-anthropic-api-key
GOOGLE_API_KEY=your-google-api-key
GROQ_API_KEY=your-groq-api-key
```

---

## Security Best Practices

1. **Never commit credentials to version control**
   - Use `.env` file (already in .gitignore)
   - Use environment variables in production

2. **Use separate credentials for development and production**
   - Create different apps for each environment
   - Use different API keys

3. **Rotate credentials regularly**
   - Update access tokens periodically
   - Revoke unused credentials

4. **Limit permissions**
   - Only request necessary permissions
   - Use least privilege principle

5. **Monitor usage**
   - Check API usage dashboards
   - Set up alerts for unusual activity

---

## Troubleshooting

### Common Issues

1. **Invalid Token Errors**
   - Ensure tokens are not expired
   - Regenerate access tokens if needed
   - Check token permissions

2. **Permission Denied**
   - Verify required permissions are granted
   - Check app is approved for required scopes
   - Ensure user has necessary permissions

3. **Rate Limiting**
   - Check platform rate limits
   - Implement backoff strategy
   - Use caching where appropriate

4. **Callback URL Mismatch**
   - Ensure callback URLs match exactly
   - Include trailing slashes if required
   - Use HTTPS in production

### Getting Help

- Check platform documentation
- Review API error messages
- Test with platform's API explorer
- Check application logs

---

## Additional Resources

- [LinkedIn Developer Documentation](https://learn.microsoft.com/en-us/linkedin/shared/references/v2/developer-guide)
- [Instagram Graph API](https://developers.facebook.com/docs/instagram-graph-api)
- [Facebook Graph API](https://developers.facebook.com/docs/graph-api)
- [Twitter API Documentation](https://developer.twitter.com/en/docs/twitter-api)
- [Google Drive API](https://developers.google.com/drive/api/guides/overview)
- [OpenAI API Documentation](https://platform.openai.com/docs)
- [Anthropic API Documentation](https://docs.anthropic.com)
