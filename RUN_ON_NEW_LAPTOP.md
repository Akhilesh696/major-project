# AgriTrust ML - Portable Setup Guide

## Prerequisites
- Python 3.10+ (recommended 3.11-3.14)
- Node.js 20+ & npm

## First-Time Install (run once)
1. cd agritrust-backend && pip install -r requirements.txt && copy .env.example .env
2. cd ..\agritrust-contracts && npm install
3. cd ..\agritrust-frontend && npm install

## Run Website (Easy)
Double-click START_AGRITRUST.bat (or run the 3 commands below):
- Terminal 1: cd agritrust-contracts && npx hardhat node --port 8545
- Terminal 2: cd agritrust-contracts && npx hardhat run scripts/deploy.js --network localhost && cd ..\agritrust-backend && python -m uvicorn main:app --host 127.0.0.1 --port 8000
- Terminal 3: cd agritrust-frontend && npm run dev -- --port 5173 --strictPort

Open: http://localhost:5173
