param(
    [Parameter(Mandatory = $true)][string]$Project,
    [string]$Region = "us-central1",
    [string]$Service = "support-agent",
    [Parameter(Mandatory = $true)][string]$ServiceAccount
)

gcloud run deploy $Service `
    --source . `
    --project $Project `
    --region $Region `
    --service-account $ServiceAccount `
    --set-env-vars "GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=$Project,GOOGLE_CLOUD_LOCATION=$Region" `
    --allow-unauthenticated:$false
