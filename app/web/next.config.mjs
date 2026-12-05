/** @type {import('next').NextConfig} */
const nextConfig = {
  // Stops `next dev` scaffolding AGENTS.md / CLAUDE.md when it detects an AI
  // coding agent in the environment. Without this it re-creates them on boot.
  agentRules: false,
  sassOptions: {
    silenceDeprecations: ["legacy-js-api"],
  },
};

export default nextConfig;
