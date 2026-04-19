
import { db } from "@/config/db";

import { hashPassword,verifyPassword } from "@/modules/auth/auth.service";



function getEnvOrThrow(key: string): string {
  const value = process.env[key];

  if (!value) {
    throw new Error(`Missing required environment variable: ${key}`);
  }

  return value;
}

export async function SeedAdminUser(){
    const email = getEnvOrThrow("SEED_ADMIN_EMAIL");
    const password = getEnvOrThrow("SEED_ADMIN_PASSWORD");

    const existing = await db.user.findUnique({
        where:{email},
    })

    if (existing) {
        console.log("User already exists")
        return
    }
    const passwordHash = await hashPassword(password)

    const user = await db.user.create({
    data: {
      email,
      passwordHash,
      fullName: "Super Admin",
      isSuperAdmin: true,
      isActive: true,
    },
  });


  console.log(" Super admin created:");
  console.log({
    email: user.email,
    password,
  });


}

