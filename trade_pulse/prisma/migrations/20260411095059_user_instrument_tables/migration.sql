-- CreateEnum
CREATE TYPE "AssetClass" AS ENUM ('crypto', 'equity', 'forex');

-- CreateEnum
CREATE TYPE "KycStatus" AS ENUM ('pending', 'documents_uploaded', 'approved', 'rejected');

-- CreateTable
CREATE TABLE "instruments" (
    "id" SERIAL NOT NULL,
    "public_id" UUID NOT NULL DEFAULT uuidv7(),
    "symbol" VARCHAR(20) NOT NULL,
    "base_currency" VARCHAR(10) NOT NULL,
    "quote_currency" VARCHAR(10) NOT NULL,
    "asset_class" "AssetClass" NOT NULL,
    "display_name" VARCHAR(100),
    "tick_size" DECIMAL(20,8) NOT NULL DEFAULT 0.01,
    "lot_size" DECIMAL(20,8) NOT NULL DEFAULT 1,
    "min_quantity" DECIMAL(20,8) NOT NULL DEFAULT 0.001,
    "max_quantity" DECIMAL(20,8) NOT NULL DEFAULT 1000000,
    "max_leverage" DECIMAL(5,2) NOT NULL DEFAULT 1.0,
    "is_active" BOOLEAN NOT NULL DEFAULT true,
    "trading_hours" JSONB,
    "margin_rate" DECIMAL(5,4) NOT NULL DEFAULT 1.0,
    "created_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "instruments_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "users" (
    "id" SERIAL NOT NULL,
    "public_id" UUID NOT NULL DEFAULT uuidv7(),
    "email" VARCHAR(255) NOT NULL,
    "password_hash" VARCHAR(255) NOT NULL,
    "full_name" VARCHAR(255),
    "kyc_status" "KycStatus" NOT NULL DEFAULT 'pending',
    "kyc_documents" JSONB,
    "is_active" BOOLEAN NOT NULL DEFAULT true,
    "created_at" TIMESTAMPTZ(6) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMPTZ(6) NOT NULL,

    CONSTRAINT "users_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE UNIQUE INDEX "instruments_public_id_key" ON "instruments"("public_id");

-- CreateIndex
CREATE UNIQUE INDEX "instruments_symbol_key" ON "instruments"("symbol");

-- CreateIndex
CREATE UNIQUE INDEX "users_public_id_key" ON "users"("public_id");

-- CreateIndex
CREATE UNIQUE INDEX "users_email_key" ON "users"("email");
