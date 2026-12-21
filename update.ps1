# Usage:  .\update.ps1 "what changed"
# Takes the newest ndr-rescue*.zip in Downloads, copies it over this folder, tests, commits, pushes.
param([Parameter(Mandatory)][string]$Message)
Set-Location $PSScriptRoot

if (git status --porcelain) { Write-Host "You have uncommitted changes. Commit them first so nothing is lost."; exit 1 }

$zip = Get-ChildItem "$HOME\Downloads\ndr-rescue*.zip" | Sort-Object LastWriteTime | Select-Object -Last 1
if (-not $zip) { Write-Host "No ndr-rescue zip found in Downloads."; exit 1 }
Write-Host "Using $($zip.Name)"
Expand-Archive $zip.FullName -DestinationPath . -Force

if (-not (git status --porcelain)) { Write-Host "Nothing new in that zip."; exit 0 }
git status --short

python -m pytest -q
if ($LASTEXITCODE -ne 0) { Write-Host "Tests failed. Nothing committed. To undo: git restore .  then  git clean -fd"; exit 1 }

if ((Read-Host "Commit and push these files? (y/n)") -ne "y") { exit 0 }
git add -A
git commit -m $Message -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`nClaude-Session: https://claude.ai/code/session_015zyytsH86XTnAVTSSNXb4Y"
git push
