import type { NextConfig } from "next";

if (
  process.env.VERCEL === "1" &&
  process.env.CAREERRADAR_PRIVATE_PREVIEW_ENABLED !== "true"
) {
  throw new Error("Vercel builds require CareerRadar private preview mode");
}

const config: NextConfig = {
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Robots-Tag", value: "noindex, nofollow, noarchive" },
        ],
      },
    ];
  },
  async redirects() {
    return [{ source: "/", destination: "/en", permanent: false }];
  },
};
export default config;
