// Ponte para a API do IBGE: regras e motivo em lib/ponte.ts.

import { ORIGEM_IBGE, repassa } from "@/lib/ponte";

export const maxDuration = 60;

export async function GET(request: Request, ctx: { params: Promise<{ caminho: string[] }> }) {
  return repassa(request, ORIGEM_IBGE, (await ctx.params).caminho);
}
