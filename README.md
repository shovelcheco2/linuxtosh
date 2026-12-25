# Linuxtosh

[![Versão](https://img.shields.io/github/v/release/shovelcheco2/linuxtosh?label=vers%C3%A3o)](https://github.com/shovelcheco2/linuxtosh/releases/latest)
[![Plataforma](https://img.shields.io/badge/plataforma-GNOME%2050-informational)](#requisitos)
[![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

App para Ubuntu com GNOME que aproxima o visual e o uso do macOS. Cada parte é opcional e pode ser desfeita, e o app sugere quais efeitos ligar conforme a máquina.

![Área de trabalho com barra de menus no alto, janela do Arquivos com botões coloridos à esquerda e dock embaixo](docs/mesa.jpg)

- Barra no alto com os menus do programa em uso e o relógio à direita
- Central de controle com rede, som, brilho, música e foco
- Dock que aumenta os ícones ao passar o mouse
- Grade de programas em janela, com busca e categorias
- Botões de janela coloridos à esquerda, também no Firefox, nos navegadores Chromium, no VS Code e no Obsidian
- Ícones, pastas, seta do mouse, fonte e cor de destaque
- Tela de bloqueio com o relógio no alto e a senha embaixo
- Vidro sólido, quase sólido ou translúcido, com sugestão conforme a placa de vídeo
- Prévia do que vai mudar antes de aplicar
- Restaurar devolve tudo como estava, e reaplicar traz suas escolhas de volta

Tudo acompanha o modo claro ou escuro do sistema.

| Claro | Escuro |
| --- | --- |
| ![Área de trabalho no modo claro, com a janela do Arquivos aberta](docs/mesa.jpg) | ![A mesma área de trabalho no modo escuro](docs/mesa-escuro.jpg) |
| ![Central com Wi-Fi, música, foco, atalhos e volume em peças de vidro claro](docs/central.jpg) | ![A Central em vidro escuro](docs/central-escuro.jpg) |
| ![Menu Arquivo aberto na barra do alto](docs/menus.jpg) | ![O menu Arquivo no modo escuro](docs/menus-escuro.jpg) |
| ![Calendário e eventos do dia abertos no canto direito](docs/calendario.jpg) | ![O calendário no modo escuro](docs/calendario-escuro.jpg) |
| ![Grade de programas aberta sobre a área de trabalho, com busca e categorias](docs/programas.jpg) | ![A grade de programas no modo escuro](docs/programas-escuro.jpg) |
| ![Janela do Linuxtosh com um interruptor para cada parte](docs/app.png) | ![A janela do Linuxtosh no modo escuro](docs/app-escuro.png) |

Tela de bloqueio:

![Tela de bloqueio com data e hora no alto e campo de senha embaixo](docs/bloqueio.jpg)

## Mais funções do macOS

O Linuxtosh cuida do visual e da área de trabalho. Estes outros projetos meus trazem funções que o macOS tem e o GNOME não; cada um se instala à parte.

| No macOS | No GNOME | O que faz |
| --- | --- | --- |
| Spotlight | [Nexo](https://github.com/shovelcheco2/nexo) | Busca apps, arquivos, configurações e contas pelo teclado |
| Quick Look | [Unveil](https://github.com/shovelcheco2/unveil) | Prévia do arquivo selecionado com a tecla Espaço |
| AirDrop e área de transferência universal | [Duplex](https://github.com/shovelcheco2/duplex) | Troca arquivos, textos e links entre computadores e o celular Android |
| Reabrir janelas ao entrar novamente | [Retomada](https://github.com/shovelcheco2/retomada) | Reabre os apps com cada janela no lugar em que estava |
| Cantos ativos: mostrar a mesa | [Show Desktop Corner](https://github.com/shovelcheco2/show-desktop-corner) | Leva o mouse ao canto inferior direito para ver a área de trabalho, e de novo para voltar |

O [Shovelcheco Hub](https://github.com/shovelcheco2/shovelcheco-hub) instala e atualiza esses projetos.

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

Fotos de fundo das capturas: *Bluebells Suspended In Time*, de mendhak, e *Winter Grand Triangle*, de Hajime Mizuno, do pacote de papéis de parede do Ubuntu, sob a [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.pt-br).

## Licença

[MIT](LICENSE)
