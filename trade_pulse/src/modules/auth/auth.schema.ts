import { z } from "zod";

// Register 

export const RegisterSchema = z.object({
  email: z
    .email("Invalid email address")
    .toLowerCase()
    .trim(),

  password: z
    .string()
    .min(1, "Password is required")
    .min(8, "Password must be at least 8 characters")
    .max(72, "Password must be under 72 characters") // Argon2 input limit
    .regex(/[A-Z]/, "Password must contain at least one uppercase letter")
    .regex(/[0-9]/, "Password must contain at least one number"),

  fullName: z
    .string()
    .min(2, "Full name must be at least 2 characters")
    .max(255)
    .trim()
    .optional(),
});

export type RegisterInput = z.infer<typeof RegisterSchema>;

// ─── Login ────

export const LoginSchema = z.object({
  email: z
    .email("Invalid email address")
    .toLowerCase()
    .trim(),

  password: z.string() .min(1, "Password is required"),
});

export type LoginInput = z.infer<typeof LoginSchema>;

//  Refresh 

export const RefreshSchema = z.object({
  refreshToken: z.string().min(1, "Refresh token is required"),
});

export type RefreshInput = z.infer<typeof RefreshSchema>;

//  Change Password 

export const ChangePasswordSchema = z
  .object({
    currentPassword: z.string().min(1, "Current password is required"),
    newPassword: z
      .string()
      .min(8, "New password must be at least 8 characters")
      .max(72)
      .regex(/[A-Z]/, "Must contain at least one uppercase letter")
      .regex(/[0-9]/, "Must contain at least one number"),
    confirmPassword: z.string(),
  })
  .refine((data) => data.newPassword === data.confirmPassword, {
    message: "Passwords do not match",
    path: ["confirmPassword"],
  })
  .refine((data) => data.currentPassword !== data.newPassword, {
    message: "New password must be different from current password",
    path: ["newPassword"],
  });

export type ChangePasswordInput = z.infer<typeof ChangePasswordSchema>;