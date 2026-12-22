# Como ligar (melhor no PC)

1. Crie um repositorio NOVO e PUBLICO no seu GitHub (nao use fork).
   Publico porque 12h/dia estoura os minutos gratis de repo privado.
2. Envie os arquivos desta pasta. Se a pasta .github nao subir, use
   "Add file > Create new file", digite .github/workflows/meu-bot.yml e cole o conteudo.
3. Settings > Secrets and variables > Actions > New repository secret:
   - YOUTUBE_COOKIES: entre no YouTube numa janela anonima, F12 > Network,
     recarregue, clique numa requisicao para youtube.com, copie o valor de "Cookie",
     e feche a janela sem deslogar.
   - DISCORD_WEBHOOK_URL: Discord > editar canal > Integracoes > Webhooks.
4. Aba Variables (opcional): YT_VIDEO (link da live), YT_HANDLE (padrao Skinnyy07),
   INTERVAL_SECONDS (padrao 3).
5. Actions > Meu Bot > Run workflow para testar. Para rodar sozinho
   as 00:00 e 12:00, configure o cron-job.org.

O cookie da acesso a sua conta: so coloque em Secrets, nunca em arquivo,
print ou mensagem pra ninguem. O contador fica em state.json (nao apague).
