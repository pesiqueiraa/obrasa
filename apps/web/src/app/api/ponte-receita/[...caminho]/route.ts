// Ponte para os dados abertos da Receita Federal: regras e motivo em lib/ponte.ts.

import { ORIGEM_RECEITA, repassa } from "@/lib/ponte";

export const maxDuration = 60;

export async function GET(request: Request, ctx: { params: Promise<{ caminho: string[] }> }) {
  return repassa(request, ORIGEM_RECEITA, (await ctx.params).caminho);
}
