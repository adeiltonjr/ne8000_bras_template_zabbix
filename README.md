# BRAS NE8000 — template, dashboard e coletor de VLANs

Pacote reutilizável v1.0.0, atualizado em 07/12/2026. Templates, dashboard e coletor de sessões por VLAN para Huawei NE8000. A instalação exige configurar os dados do seu ambiente.

## Conteúdo

- `Template-BRAS-NE8000-Zabbix-8.0.json`: template **Huawei NE8000 BRAS - Operacao Unificada**, exportação nativa do Zabbix 8.0, com 33 itens principais e 12 regras de descoberta. Inclui itens/protótipos dependentes e triggers; não depende de outro template pai.
- `Dashboard-BRAS-NE8000-IMPORTAR.json`: dashboard em formato clássico de importação, com 30 painéis (incluindo rodapé de autoria), seleção de datasource MySQL e variável `HostID`. Mantém os títulos, opções e estilos salvos na dashboard atual.
- `scripts/`: coletor de VLANs, configuração de exemplo, serviço/timer systemd e instalador. A lógica de contagem/alarme é a instalada; o acesso SQL/SNMP foi separado em configuração para não fixar IP e IDs de outra instalação.
- `SHA256SUMS.txt`: integridade dos arquivos do pacote.

Não contém senhas, comunidades SNMP, tokens, banco de dados, histórico de clientes ou o estado dos alarmes da produção.

Baixe por **Code → Download ZIP** ou clone:

```bash
git clone https://github.com/adeiltonjr/ne8000_bras_template_zabbix.git
```

### QinQ e critério de agrupamento

O coletor aceita VLAN simples e valores compostos QinQ (16 bits por identificador), validados contra sessões reais. Em QinQ, agrupa pela **VLAN externa**; as internas sob a mesma externa são somadas. Portanto, este painel não separa cada par externa/interna, nem identifica a queda de uma interna se a externa continuar acima dos limites. VLANs iguais em interfaces diferentes também são agregadas. Essa é a unidade dos alertas e da contagem de VLANs configuradas.


## 1. Importar o template no Zabbix

1. Em **Coleta de dados → Templates → Importar**, selecione `Template-BRAS-NE8000-Zabbix-8.0.json`.
2. Para Zabbix **7.4**, use `Template-BRAS-NE8000-Zabbix-7.4.json`, validado pelo importador nativo e instalado em 7.4.11. Para **8.0**, use o arquivo 8.0. Importe somente uma versão. Zabbix 6.x e 7.0 não foram homologados neste pacote.
3. Associe o template ao host do BRAS. Configure a interface SNMP e a comunidade/credencial no próprio Zabbix.
4. Evite associar simultaneamente templates antigos que coletem os mesmos itens. Revise a associação antes de remover qualquer template; não use exclusão de histórico indiscriminadamente.
5. Aguarde as descobertas e confira **Dados recentes**. CPU, memória, fontes, fans, óptica, BGP, pools, rotas e contadores globais vêm do SNMP e do pré-processamento do template. Não precisam do script de VLANs.
6. Revise as macros e o item de disponibilidade SSH `net.tcp.service[ssh,,2227]`, pois a porta de gerenciamento pode ser diferente no destino.

O modelo/VRP precisa oferecer as mesmas tabelas SNMP. A existência do item não garante que outra versão de firmware exponha o OID.

## 2. Preparar e importar a dashboard

Instalação Linux com Grafana por pacote, usando o comando presente na VM de origem:

```bash
sudo grafana cli plugins install orchestracities-iconstat-panel 1.2.3
sudo systemctl restart grafana-server
```

Em Grafana por Docker, instale o plugin no contêiner/imagem ou na configuração persistente dessa instalação, não no host. O pacote não instala Grafana nem plugins automaticamente.

1. Cadastre um datasource **MySQL**, apontando ao banco MySQL/MariaDB do Zabbix. Use usuário somente leitura; não use o administrador do banco. O plugin Zabbix não substitui este datasource: os painéis atuais usam SQL direto.
2. No Grafana, **Dashboards → New/Novo → Import**, envie `Dashboard-BRAS-NE8000-IMPORTAR.json`.
3. Escolha o datasource MySQL solicitado na importação.
4. Na dashboard, abra **Settings/Configurações → Variables/Variáveis → HostID**. Troque `0` pelo ID numérico do host BRAS no Zabbix de destino e salve. Esse ID aparece na URL de edição do host; não é o IP.
5. O UID de importação é `bras-ne8000-import`, diferente do original, para evitar substituir a dashboard atual por engano.
6. Confira o seletor Enlace e os valores com Dados recentes do Zabbix.

**Escopo deste painel:** foi feito para o BRAS NE8000 atual. Algumas consultas usam índices específicos de CPU/memória e componentes descobertos (por exemplo `17367041`). Em outro NE8000, confira os índices em Dados recentes e ajuste as consultas desses painéis. `HostID` sozinho não torna todos os índices universais. O texto de identificação inicial também pode ser editado para o provedor de destino.

Dashboard de 30 painéis (incluindo rodapé de autoria), baseada na versão salva do Grafana. Implantada também em Grafana 13.0.2 com Zabbix 7.4.11; consultas SQL de hardware, clientes, pools, óptica e VLANs verificadas com dados reais. A importação genérica requer selecionar datasource e HostID. Não há homologação para todas as versões do Grafana, bancos ou firmwares.

## 3. Script extra: quando precisa dele?

**Sim, para os clientes por VLAN e alarmes por VLAN.** O serviço lê as tabelas SNMP de sessões e VLANs configuradas, confere os totais com os itens globais já coletados e envia JSON ao item trapper `bras.vlan.monitor` pelo `zabbix_sender`.

Sem esse serviço, os itens SNMP continuam funcionando; a tabela e os alarmes dependentes de VLAN ficam sem novas amostras.

Pré-requisitos desta versão do coletor:

- Linux com systemd, Python 3, cliente MySQL/MariaDB, Net-SNMP e zabbix_sender.
- Instalação no **servidor Zabbix**, com o trapper aceitando dados em `127.0.0.1:10051`.
- Banco Zabbix **MySQL/MariaDB**. Este coletor não suporta PostgreSQL sem adaptação.
- Acesso SNMP **v2c** ao BRAS. Para SNMPv3 o helper precisa ser adaptado; não reduza a segurança de uma rede existente só para usar este exemplo.
- Itens `CurrentSessions`, `bras.clients.ipoe` e `bras.interface.metadata` com coleta válida; os dois contadores de clientes devem ter amostras recentes (até 180 segundos).
- Usuário SQL com SELECT no banco Zabbix, configurado em arquivo local protegido.

### Instalação nova em Debian/Ubuntu

No servidor Zabbix de destino, após extrair o ZIP:

```bash
sudo apt-get update
sudo apt-get install python3 default-mysql-client snmp zabbix-sender
cd ne8000_bras_template_zabbix/scripts
sudo bash instalar.sh
```

O pacote `zabbix-sender` deve estar disponível no repositório Zabbix da sua instalação. O instalador **não ativa o timer**, não altera o Zabbix e recusa sobrescrever uma instalação existente.

Edite os arquivos de configuração:

```bash
sudoedit /etc/ne8k-vlan-monitor/config.json
sudoedit /etc/ne8k-vlan-monitor/mysql.cnf
sudo install -m 600 /dev/null /etc/ne8k-vlan-monitor/community
sudoedit /etc/ne8k-vlan-monitor/community
```

- `host_id`: ID numérico do host BRAS no Zabbix. Não deixe `0`.
- `snmp_address`: IP de gerenciamento do BRAS, ou `IP:PORTA` se necessário.
- `database`: nome do banco Zabbix.
- `mysql.cnf`: usuário/senha de leitura, host e porta do banco. Substitua os exemplos; não compartilhe esse arquivo preenchido.
- `community`: somente a comunidade SNMP, em uma linha. Não copie senhas para o chat.

**Não execute o comando `install /dev/null` acima sobre um arquivo de comunidade já preenchido**, pois ele o esvazia; essa etapa é apenas para instalação nova.

Teste sem enviar amostras nem substituir o estado dos alarmes:

```bash
sudo python3 /usr/local/libexec/ne8k-vlan-monitor/vlan-monitor.py --dry-run
```

Esse teste cria o diretório/arquivo de lock se necessário, lê SQL/SNMP e mostra um resumo. Se retornar erro de tabela, contagem ou credencial, corrija antes de ativar. Não converta falha de coleta em zero clientes.

Depois do teste bem-sucedido:

```bash
sudo systemctl start ne8k-vlan-monitor.service
sudo journalctl -u ne8k-vlan-monitor.service -n 30 --no-pager
sudo systemctl enable --now ne8k-vlan-monitor.timer
sudo systemctl list-timers ne8k-vlan-monitor.timer
```

Confirme no Zabbix uma amostra recente em `bras.vlan.monitor`, a descoberta de VLANs e os itens derivados. O Grafana exibirá esses dados através do banco; não é ele que calcula os alarmes.

### Regras de alarme e estado

- Separação de sessões por **PPPoE e IPoE**.
- Queda de pelo menos **20% e 20 clientes**, sustentada por **2 minutos**; queda total de grupo antes ativo também entra nessa lógica.
- Recuperação somente após voltar a **95% da referência anterior**, sustentada por **3 minutos**.
- VLAN configurada sem clientes: alerta de possível desuso após **24 horas de monitoramento válido**; não prova desuso nem autoriza remover a VLAN.
- Aquecimento inicial: ao menos 3 amostras cobrindo 2 minutos.
- Timer solicitado a cada 60 segundos; o tempo efetivo inclui a duração das coletas. Lacunas superiores a 150 segundos interferem nos períodos de confirmação. Não há garantia de coleta exatamente a cada minuto.
- Amostras com sessões inconsistentes são rejeitadas. Ausência de coleta não equivale a zero.
- Estado persistente: `/var/lib/ne8k-vlan-monitor/`. Faça backup desse diretório antes de atualizar o coletor e restaure-o no mesmo host. Não copie o estado de um BRAS para outro.
- Este instalador atende **um BRAS**. Para múltiplos, são necessários configuração, serviço e estado separados; não execute dois coletores compartilhando o mesmo estado.

### Se já está instalado na VM atual

Não é necessário reinstalar: o coletor já existe na VM de origem. Este ZIP é uma exportação para guardar ou implantar em outro ambiente. Para substituir a instalação atual, planeje a migração dos arquivos de configuração e preserve o diretório de estado; o instalador não sobrescreve silenciosamente.

## Verificação rápida de problemas

- Só VLANs sem dados: confira serviço/timer, trapper, `zabbix_sender` e os contadores globais recentes.
- Ícones ausentes: confira `orchestracities-iconstat-panel` e a versão do plugin.
- Todos os painéis sem dados: confira datasource MySQL, permissões SQL e `HostID`.
- Somente CPU/fonte/fan sem dados: confira os índices das chaves descobertas no equipamento de destino.
- Não importe o template novamente sobre outros equivalentes sem revisar as duplicidades.

## Autoria e doações

**Criado e elaborado por AJ Network.**

Se o template, a dashboard ou o coletor ajudaram sua operação, você pode apoiar o projeto com uma **doação opcional via Pix**.

**Chave Pix (e-mail): `adeiltonjr@gmail.com`**

A doação é voluntária e não é necessária para utilizar os arquivos.

## Testes do coletor

```bash
python3 -m unittest discover -s tests -v
bash -n scripts/instalar.sh
```

Os testes não acessam equipamentos nem exigem credenciais. Cobrem VLAN simples, QinQ, rejeição de codificação inválida e manutenção do alarme até recuperação sustentada.
