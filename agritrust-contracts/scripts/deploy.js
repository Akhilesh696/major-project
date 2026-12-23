const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  const network = await hre.ethers.provider.getNetwork();
  console.log("Deploying AgriTrustBatchRegistry with account:", deployer.address);

  const balance = await hre.ethers.provider.getBalance(deployer.address);
  console.log("Account balance:", hre.ethers.formatEther(balance), "ETH");

  const AgriTrustBatchRegistry = await hre.ethers.getContractFactory("AgriTrustBatchRegistry");
  const registry = await AgriTrustBatchRegistry.deploy();
  await registry.waitForDeployment();

  const contractAddress = await registry.getAddress();
  const deployTx = registry.deploymentTransaction();
  const receipt = await deployTx.wait();
  const bytecode = await hre.ethers.provider.getCode(contractAddress);
  if (!bytecode || bytecode === "0x") {
    throw new Error("Deployed contract bytecode is empty!");
  }

  // Export ABI & deployment metadata to backend
  const artifact = await hre.artifacts.readArtifact("AgriTrustBatchRegistry");
  const backendAbiDir = path.resolve(__dirname, "../../agritrust-backend/abi");
  fs.mkdirSync(backendAbiDir, { recursive: true });
  fs.writeFileSync(
    path.join(backendAbiDir, "AgriTrustBatchRegistry.json"),
    JSON.stringify(artifact.abi, null, 2)
  );
  const deploymentInfo = {
    contractName: "AgriTrustBatchRegistry",
    contractAddress,
    deploymentTxHash: deployTx.hash,
    blockNumber: receipt.blockNumber,
    chainId: Number(network.chainId),
    networkName: hre.network.name,
    deployer: deployer.address,
    deployedAt: new Date().toISOString(),
  };
  fs.writeFileSync(
    path.join(backendAbiDir, "deployment.json"),
    JSON.stringify(deploymentInfo, null, 2)
  );

  // Update CONTRACT_ADDRESS in backend .env without touching private keys
  const envPath = path.resolve(__dirname, "../../agritrust-backend/.env");
  if (fs.existsSync(envPath)) {
    let envText = fs.readFileSync(envPath, "utf8");
    if (envText.includes("CONTRACT_ADDRESS=")) {
      envText = envText.replace(/CONTRACT_ADDRESS=.*/g, `CONTRACT_ADDRESS=${contractAddress}`);
    } else {
      envText += `\nCONTRACT_ADDRESS=${contractAddress}\n`;
    }
    fs.writeFileSync(envPath, envText, "utf8");
  }

  console.log("\n------------------------------------------------");
  console.log("AgriTrustBatchRegistry deployed & verified!");
  console.log("Contract Address:", contractAddress);
  console.log("Deployment Tx Hash:", deployTx.hash);
  console.log("Block Number:", receipt.blockNumber);
  console.log("Chain ID:", Number(network.chainId));
  console.log("------------------------------------------------\n");
}

main().catch((error) => {
  console.error("Deployment failed:", error);
  process.exitCode = 1;
});
