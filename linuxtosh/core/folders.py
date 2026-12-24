FOLDERS = {
    "claro": "original", "azul": "#0a7aff", "roxo": "#aa5adc", "rosa": "#ff4f94", "vermelho": "#fe342c",
    "laranja": "#ff8b1d", "amarelo": "#ffc61d", "verde": "#27d83d", "grafite": "#7c7c82",
}

# Desenhos numa grade de 16, com os vazados pelo preenchimento "evenodd".
SYMBOLS = {
    "estrela": "M8 .8l2.2 4.7 5.1.6-3.8 3.5 1 5.1L8 12.2l-4.5 2.5 1-5.1L.7 6.1l5.1-.6z",
    "coracao": "M8 14.6C2.6 10.7.8 8.3.8 5.5a3.8 3.8 0 0 1 7.2-1.7 3.8 3.8 0 0 1 7.2 1.7c0 2.8-1.8 5.2-7.2 9.1z",
    "documento": "M4 1h5v4.2A.8.8 0 0 0 9.8 6H14v7.5A1.5 1.5 0 0 1 12.5 15h-8.5A1.5 1.5 0 0 1 2.5 13.5V2.5"
                 "A1.5 1.5 0 0 1 4 1zM10.2 1.2L13.8 4.8H10.2z",
    "livro": "M7.4 3.2C5.7 2.2 3.5 2 1 2.3v10.5c2.5-.3 4.7-.1 6.4.9zM8.6 3.2c1.7-1 3.9-1.2 6.4-.9v10.5"
             "c-2.5-.3-4.7-.1-6.4.9z",
    "trabalho": "M5 4V2.8A1.3 1.3 0 0 1 6.3 1.5h3.4A1.3 1.3 0 0 1 11 2.8V4h2.5A1.5 1.5 0 0 1 15 5.5v7.5"
                "a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 1 13V5.5A1.5 1.5 0 0 1 2.5 4zM6.3 4h3.4V2.8H6.3z",
    "codigo": "M5 3l1.3 1.3L2.9 8l3.4 3.7L5 13 .4 8zM11 3L9.7 4.3 13.1 8l-3.4 3.7L11 13l4.6-5z",
    "terminal": "M2.5 2h11A1.5 1.5 0 0 1 15 3.5v9a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 1 12.5v-9"
                "A1.5 1.5 0 0 1 2.5 2zM3.5 5.8L5.7 8l-2.2 2.2 1 1L7.7 8 4.5 4.8zM8 10v1.4h4.5V10z",
    "foto": "M5.2 3l.9-1.5h3.8L10.8 3h2.7A1.5 1.5 0 0 1 15 4.5v8a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 1 12.5v-8"
            "A1.5 1.5 0 0 1 2.5 3zM8 5a3.4 3.4 0 1 0 0 6.8A3.4 3.4 0 0 0 8 5zM8 6.5a1.9 1.9 0 1 1 0 3.8"
            "A1.9 1.9 0 0 1 8 6.5z",
    "video": "M2.3 3.5h6.9a1.5 1.5 0 0 1 1.5 1.5v6a1.5 1.5 0 0 1-1.5 1.5H2.3A1.5 1.5 0 0 1 .8 11V5"
             "a1.5 1.5 0 0 1 1.5-1.5zM11.8 7l3.4-2.5v7L11.8 9z",
    "musica": "M13.5 1v10.3a2.4 2.1 0 1 1-1.5-1.9V4.8L6.5 6v7.1A2.4 2.1 0 1 1 5 11.2V2.9z",
    "jogo": "M4.8 3.5h6.4c2.3 0 3.9 3 4 6.6.1 3.2-2 3.3-3.6.6H4.4C2.8 13.4.7 13.3.8 10.1c.1-3.6 1.7-6.6 4-6.6z"
            "M4.5 5.5v1.2H3.3v1.2h1.2v1.2h1.2V7.9h1.2V6.7H5.7V5.5zM11 6.3a1.1 1.1 0 1 0 0 2.2 1.1 1.1 0 0 0 0-2.2z",
    "nuvem": "M4.3 13a3.5 3.5 0 0 1-.4-7A4.4 4.4 0 0 1 12.3 6.6 3.25 3.25 0 0 1 12.2 13z",
    "casa": "M8 1.3L15.2 8h-2v5.5a1 1 0 0 1-1 1H9.7V10H6.3v4.5H3.8a1 1 0 0 1-1-1V8h-2z",
    "cadeado": "M4 7V5a4 4 0 0 1 8 0v2h.5A1.5 1.5 0 0 1 14 8.5V13a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 2 13V8.5"
               "A1.5 1.5 0 0 1 3.5 7zM5.6 7h4.8V5a2.4 2.4 0 0 0-4.8 0z",
    "saude": "M5.7 1.5h4.6v4.2h4.2v4.6h-4.2v4.2H5.7v-4.2H1.5V5.7h4.2z",
    "grafico": "M1.5 9h3v5.5h-3zM6.5 5h3v9.5h-3zM11.5 1.5h3v13h-3z",
}
SYMBOL = '<g transform="translate(5.366 6.425) scale(.3875)" fill-rule="evenodd">' \
         '<path transform="translate(0 .7)" d="{path}" fill="#fff" opacity=".28"/>' \
         '<path d="{path}" opacity=".42"/></g>'


def icon_name(color: str, symbol: str) -> str:
    """Sem o tema, o GTK corta o nome nos hifens até achar o "folder" comum."""
    return f"folder-linuxtosh-{color}-{symbol}"


def with_symbol(drawing: str, symbol: str) -> str:
    return drawing.replace("</svg>", SYMBOL.format(path=SYMBOLS[symbol]) + "</svg>")
