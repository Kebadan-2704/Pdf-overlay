import type { MetadataRoute } from "next";
import { getSiteUrl } from "@/lib/site-url";

export default function robots(): MetadataRoute.Robots {
  const baseUrl = getSiteUrl();
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/privacy", "/terms"],
        disallow: ["/editor/", "/history", "/settings", "/workspace"],
      },
    ],
    sitemap: `${baseUrl}/sitemap.xml`,
  };
}
