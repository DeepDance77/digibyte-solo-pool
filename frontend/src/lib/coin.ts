export const COIN = {
  name: "DigiByte (DGB)",
  addressExample: "D… oder dgb1…",
  payoutHelp: "Form: DigiByte-Adresse ohne Vorsatz, z. B. D… (Standardadresse), S… (Skript-Adresse) oder dgb1… (Bech32). Die Adresse muss zum Mainnet passen.",
  minerUserHelp: "Im Miner als Benutzername: <Adresse>.<Workername>. Der Pool zahlt immer an die im Dashboard hinterlegte Adresse.",
  algoNote: "SHA-256-basierte Node: Sie arbeitet mit dem SHA-256-Verfahren (doppeltes SHA-256, „SHA256d“). Dein Miner muss dieses Verfahren beherrschen. DigiByte hat fünf Mining-Verfahren; dieser Pool bedient ausschließlich SHA256d.",
  feeNote: "Es gibt keine Pool-Gebühr: Die Belohnung eines gefundenen Blocks (inklusive Transaktionsgebühren) geht vollständig an deine Auszahlungsadresse.",
} as const;
