@echo off
start "AgriTrust Hardhat" cmd /k "cd agritrust-contracts && npx hardhat node --port 8545"
timeout /t 5 /nobreak >nul
start "AgriTrust Backend" cmd /k "cd agritrust-contracts && npx hardhat run scripts/deploy.js --network localhost && cd ..\agritrust-backend && python -m uvicorn main:app --host 127.0.0.1 --port 8000"
start "AgriTrust Frontend" cmd /k "cd agritrust-frontend && npm run dev -- --port 5173 --strictPort"
echo AgriTrust ML is starting... Open http://localhost:5173 in your browser.
