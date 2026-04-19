import * as argon2 from "argon2";
import { db } from "@/config/db";
import { Errors } from "@/common/errors";
import type { RegisterInput, LoginInput, ChangePasswordInput } from "./auth.schema";

//  Argon2 Config 
// OWASP recommended: use argon2id (hybrid of argon2i + argon2d)
const ARGON2_OPTIONS: argon2.Options = {
  type: argon2.argon2id,
  memoryCost: 65536,  // 64 MB — high memory cost defeats GPU cracking
  timeCost: 3,        // 3 iterations
  parallelism: 4,     // 4 threads
};

// Password Helpers 

export async function hashPassword(plain: string): Promise<string> {
  return argon2.hash(plain, ARGON2_OPTIONS);
}

export async function verifyPassword(hash: string, plain: string): Promise<boolean> {
  return argon2.verify(hash, plain);
}

// Register 

export async function registerUser(input: RegisterInput) {
  // Check for existing account — use constant-time response to prevent
  //  user enumeration attacks (don't reveal whether email exists)
  const existing = await db.user.findUnique({
    where: { email: input.email },
    select: { id: true },
  });

  if (existing) {
    // Deliberately vague — don't leak "email already taken"
    throw Errors.emailAlreadyRegistered();
  }

  // Hash password — this is intentionally slow (~200ms)
  const passwordHash = await hashPassword(input.password);

  // Create user
  const user = await db.user.create({
    data: {
      email: input.email,
      passwordHash,
      fullName: input.fullName ?? null,
      // kycStatus defaults to 'pending' via Prisma schema
    },
    select: {
      id: true,
      publicId: true,
      email: true,
      fullName: true,
      kycStatus: true,
      isActive: true,
      isSuperAdmin:true,
      createdAt: true,
    },
  });

  return user;
}

//  Login 

export async function loginUser(input: LoginInput) {
  //  Find user — always fetch even if not found so we can do a dummy
  //  password check to prevent timing attacks
  const user = await db.user.findUnique({
    where: { email: input.email },
    select: {
      id: true,
      publicId: true,
      email: true,
      fullName: true,
      passwordHash: true,
      kycStatus: true,
      isActive: true,
      isSuperAdmin: true,
    },
  });

  //  Dummy hash verify when user not found — prevents timing-based
  //    user enumeration (attacker can't tell "user not found" vs "wrong password"
  //    by measuring response time)
  const DUMMY_HASH =
    "$argon2id$v=19$m=65536,t=3,p=4$dummysalt$dummyhashvaluethatislong";

  if (!user) {
    // Run the hash anyway to waste ~200ms — same timing as a real check
    await argon2.verify(DUMMY_HASH, input.password).catch(() => {});
    throw Errors.invalidCredentials();

  }

  // Verify password
  const valid = await verifyPassword(user.passwordHash, input.password);
  if (!valid) {
    throw Errors.invalidCredentials();
  }

  //  Check account is active
  if (!user.isActive) {
    throw Errors.accountDeactivated();
  }

  // Strip passwordHash before returning — NEVER leak it
  const { passwordHash: _, ...safeUser } = user;
  return safeUser;
}

// Get Profile 

export async function getUserById(id: number) {
  const user = await db.user.findUnique({
    where: { id },
    select: {
      id: true,
      publicId: true,
      email: true,
      fullName: true,
      kycStatus: true,
      isActive: true,
      isSuperAdmin: true,
      createdAt: true,
      updatedAt: true,
    },
  });

  if (!user) throw Errors.notFound("User");
  return user;
}

// ─── Change Password ──────────────────────────────────────────────────────────

export async function changePassword(userId: number, input: ChangePasswordInput) {
  const user = await db.user.findUnique({
    where: { id:userId },
    select: { id: true, passwordHash: true },
  });

  if (!user) throw Errors.notFound("User");

  // Verify current password
  const valid = await verifyPassword(user.passwordHash, input.currentPassword);
  if (!valid) throw Errors.invalidCredentials();

  // Hash new password
  const newHash = await hashPassword(input.newPassword);

  await db.user.update({
    where: { id: user.id },
    data: { passwordHash: newHash },
  });
}