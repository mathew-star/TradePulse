import { SeedAdminUser } from "@/db/seeds/superadmin";
import { SeedInstruments } from "@/db/seeds/instruments";


async function main() {
  // await SeedAdminUser();
  await SeedInstruments();
}

main()
  .catch((e) => {
    console.error(e);
    process.exit(1);
  });