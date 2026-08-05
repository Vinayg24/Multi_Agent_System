# n8n Publishing Workflow Setup

## Step 1 — Open n8n
Go to: http://localhost:5678
Login: admin / HelloN8n@123

## Step 2 — Import the Workflow
1. Click "+ New Workflow"
2. Click the 3-dot menu (top right)
3. Click "Import from JSON"
4. Open file: n8n-workflows/linkedin-publisher.json
5. Click Import
6. Click Save (Ctrl+S)
7. Name it: "HelloHospital Social Publisher"

## Step 3 — Activate the Workflow
1. Toggle the "Active" switch to ON
2. The webhook URL becomes active:
   http://localhost:5678/webhook/hellohospital-publish

## Step 4 — Add Real API Credentials in n8n
Go to Settings → Credentials (for production):

### LinkedIn Credentials
1. Go to n8n Credentials → New
2. Search "HTTP Header Auth"
3. Name: LinkedIn Auth
4. Header: Authorization
5. Value: Bearer YOUR_LINKEDIN_ACCESS_TOKEN

### Twitter Credentials
1. New credential → Twitter OAuth2
2. Add your API keys

### Facebook Credentials
1. New credential → Facebook Graph API
2. Add your Page Access Token

## Step 5 — Test the Workflow
1. Click "Execute Workflow" in n8n
2. Or approve a post in the dashboard
3. Check the n8n execution log
4. Should show each node completing

## Step 6 — Monitor Publishing
In the dashboard go to any post and approve it.
Watch n8n execute the workflow in real time.
The post status will update to "published".

## Webhook URL
The workflow listens at:
http://localhost:5678/webhook/hellohospital-publish

This is configured in backend .env as:
N8N_PUBLISH_WEBHOOK_URL

## Environment Variables Required
Update your .env file with real credentials:

LINKEDIN_ACCESS_TOKEN=your_real_linkedin_token
LINKEDIN_ORGANIZATION_ID=your_org_id
TWITTER_BEARER_TOKEN=your_twitter_bearer_token
TWITTER_API_KEY=your_twitter_api_key
TWITTER_API_SECRET=your_twitter_api_secret
TWITTER_ACCESS_TOKEN=your_twitter_access_token
TWITTER_ACCESS_TOKEN_SECRET=your_twitter_access_token_secret
FACEBOOK_PAGE_ID=your_facebook_page_id
FACEBOOK_PAGE_ACCESS_TOKEN=your_facebook_page_access_token
INSTAGRAM_BUSINESS_ACCOUNT_ID=your_instagram_business_id
INSTAGRAM_ACCESS_TOKEN=your_instagram_access_token
