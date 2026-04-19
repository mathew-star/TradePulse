import { swagger } from "@elysiajs/swagger";
import Elysia from "elysia";
import { appConfig } from "@/config/app";
import { API_PREFIX } from "@/config/constants";

export const swaggerPlugin = new Elysia({ name: "plugin.swagger" }).use(
  swagger({
    path: "/docs",
    documentation: {
      info: {
        title: appConfig.name,
        version: appConfig.version,
        description: appConfig.description,
      },
      // servers: [
      //   { url: API_PREFIX, description: "Versioned REST API" },
      // ],
      tags: [
        { name: "System", description: "Health & diagnostics" },
        
      ],
      components: {
        securitySchemes: {
          bearerAuth: {
            type: "http",
            scheme: "bearer",
            bearerFormat: "JWT",
          },
        },
      },
    },
  })
);