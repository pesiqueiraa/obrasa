// Ponte para fontes que recusam as máquinas do GitHub Actions, usada pela coleta.
//
// O IBGE recusa conexões de fora do Brasil na API servicodados.ibge.gov.br, e as máquinas
// do GitHub ficam nos EUA (diagnóstico de 02/11/2026, docs/06). A Receita Federal derruba a
// conexão ao arquivo de arrecadação vindo de lá desde 12/11/2026 (Connection reset by peer),
// mas responde de dentro do Brasil. A função roda na Vercel em São Paulo (vercel.json,
// região gru1) e repassa o pedido sem mudar nada: mesma URL de origem, mesmo corpo, byte a
// byte. A coleta guarda a URL da fonte, não a da ponte.
//
// Fechada por padrão: sem a variável PONTE_IBGE_TOKEN (32+ caracteres) responde 404.
// Só aceita GET, só para as origens abaixo, só com o token no cabeçalho x-ponte-token.
// O arquivo da Receita tem cerca de 2,4 MB; o limite de resposta da Vercel é 4,5 MB.

import { timingSafeEqual } from "node:crypto";

export const ORIGEM_IBGE = "https://servicodados.ibge.gov.br/api/";
export const ORIGEM_RECEITA = "https://www.gov.br/receitafederal/dados/";
const SEGMENTO = /^[A-Za-z0-9._|-]+$/;
const TOKEN_MINIMO = 32;

export function tokenConfere(recebido: string | null, esperado: string | undefined): boolean {
  esperado = esperado?.trim(); // variável colada no painel pode vir com quebra de linha
  if (!esperado || esperado.length < TOKEN_MINIMO || !recebido) return false;
  const a = Buffer.from(recebido);
  const b = Buffer.from(esperado);
  return a.length === b.length && timingSafeEqual(a, b);
}

/** URL na origem para os segmentos e a query recebidos, ou null se o caminho não for aceito. */
export function urlNaOrigem(origem: string, caminho: string[], query: string): URL | null {
  if (caminho.length === 0 || caminho.length > 12) return null;
  if (caminho.some((s) => s === "." || s === ".." || !SEGMENTO.test(s))) return null;
  const url = new URL(origem + caminho.join("/"));
  if (!url.href.startsWith(origem)) return null;
  url.search = query;
  return url;
}

export const urlDoIbge = (caminho: string[], query: string) => urlNaOrigem(ORIGEM_IBGE, caminho, query);

const nada = (status: number) => new Response(null, { status, headers: { "cache-control": "no-store" } });

/** Repassa o GET para `origem`, sem seguir redirecionamento para fora dela. */
export async function repassa(request: Request, origem: string, caminho: string[]): Promise<Response> {
  if (!tokenConfere(request.headers.get("x-ponte-token"), process.env.PONTE_IBGE_TOKEN)) return nada(404);
  const url = urlNaOrigem(origem, caminho, new URL(request.url).search);
  if (!url) return nada(400);

  let resposta: Response;
  try {
    resposta = await fetch(url, {
      cache: "no-store",
      redirect: "manual", // nunca seguir para fora da origem
      headers: { "user-agent": request.headers.get("user-agent") ?? "oBrasa" },
      signal: AbortSignal.timeout(55_000),
    });
  } catch {
    return nada(504);
  }
  return new Response(resposta.body, {
    status: resposta.status,
    headers: {
      "content-type": resposta.headers.get("content-type") ?? "application/octet-stream",
      "cache-control": "no-store",
      "x-robots-tag": "noindex",
    },
  });
}
