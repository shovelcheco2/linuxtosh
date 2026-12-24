# Linuxtosh

[![Plataforma](https://img.shields.io/badge/plataforma-GNOME%2050-informational)](#requisitos)
[![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

App para Ubuntu com GNOME que aproxima o visual e o uso do macOS. Cada parte é opcional e pode ser desfeita, e o app sugere quais efeitos ligar conforme a máquina.

Em desenvolvimento, ainda sem versão para instalar.

## Instalação

```bash
curl -fsSL https://raw.githubusercontent.com/shovelcheco2/linuxtosh/main/instalar.sh | bash
```

Instala em `~/.local`, sem `sudo`. Também dá para baixar o código e rodar `./instalar.sh` dentro da pasta, ou abrir sem instalar com `python3 -m linuxtosh`.

Desinstalar: `./instalar.sh --remover`. As alterações são desfeitas antes; se você mudou algum item depois, o app pergunta o que fazer com ele.

### Requisitos

Ubuntu 26.04 com GNOME 50 em Wayland.

Os botões de janela do macOS valem também no Brave, Chrome, Chromium e Edge, incluindo os apps web; feche-os antes de aplicar ou restaurar. Vivaldi e Opera desenham a própria barra e ficam como estão.

No VS Code (e no VSCodium, Cursor e Windsurf), a barra de título passa a ser a do sistema, e os menus ficam no botão de três linhas. No Obsidian, os botões vêm de um snippet CSS gravado em cada cofre, que só vale no Linux; feche o programa antes de aplicar ou restaurar.

Com o módulo de ícones, os programas Qt 6 em Wayland ganham os botões de janela coloridos; o contorno cinza e o espaçamento são do Qt e permanecem.

O que o módulo do Firefox faz vale também para o Thunderbird, o Zen, o LibreWolf, o Floorp e o Waterfox, quando houver perfil deles.

## Desenvolvimento

```bash
python3 -m linuxtosh             # abre a janela
python3 -m linuxtosh previa cor icones seta janelas firefox navegadores editores botoes fonte dock barra    # mostra o que mudaria
python3 -m linuxtosh aplicar cor icones seta janelas firefox navegadores editores botoes fonte dock barra
python3 -m linuxtosh aplicar janelas --canto 10    # 16 (padrão), 26 ou 10
python3 -m linuxtosh aplicar cor icones --destaque azul --pastas claro --estilo padrao
python3 -m linuxtosh aplicar dock --tamanho 44 --aumento minimo --velocidade normal
python3 -m linuxtosh aplicar barra dock --vidro quase    # solido, quase (padrão) ou translucido
python3 -m linuxtosh aplicar bloqueio    # relógio no alto e senha embaixo na tela de bloqueio
python3 -m linuxtosh estado      # lista o que o Linuxtosh alterou
python3 -m linuxtosh restaurar   # desfaz as alterações e guarda as opções em uso
python3 -m linuxtosh reaplicar   # volta ao que estava antes de restaurar
python3 -m pytest tests
```

Os testes usam um dconf e uma pasta pessoal temporários, sem tocar nas configurações do usuário.

## Créditos

Desenvolvido com auxílio de ferramentas de IA.

Ícones e cursores [MacTahoe](https://github.com/vinceliuice/MacTahoe-icon-theme), de vinceliuice, sob a GPL-3.0; são baixados do projeto original ao aplicar.

Fonte [Inter](https://github.com/rsms/inter) 4.1, de The Inter Project Authors, sob a [SIL Open Font License 1.1](linuxtosh/data/fontes/OFL.txt).

Projeto independente, sem vínculo com a Apple. macOS é marca da Apple Inc.

## Licença

[MIT](LICENSE)
