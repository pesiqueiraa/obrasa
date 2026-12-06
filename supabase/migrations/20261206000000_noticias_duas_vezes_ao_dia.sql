-- Notícias duas vezes por dia: 10h e 18h de Brasília (13h e 21h UTC), no lugar de a cada
-- 30 minutos (decisão de 06/12/2026, docs/06 "Agendamento"). O projeto é de portfólio e
-- fica no plano gratuito: 48 execuções por dia gravavam o feed bruto de 16 veículos e
-- encheram o Storage em 05/12/2026. Matéria que entra e sai de um feed curto entre as duas
-- coletas deixa de ser guardada.
--
-- cron.schedule com o mesmo nome troca o horário do agendamento que já existe
-- (supabase/migrations/20261114000000_agendador.sql). Minuto 3, fora do pico de :00.

select cron.schedule('noticias', '3 13,21 * * *', $$select agendador.dispara('noticias.yml')$$);
