"""Globales Stylesheet aus den UI-Tokens. Monochrom, transparent über dem Blur,
weiße Auswahl (Balken weiß, Schrift schwarz), keine Linien/Karten. Für TV skaliert."""
from . import config as c

MONO = '"DejaVu Sans Mono", "Liberation Mono", "Noto Sans Mono", monospace'

STYLE = """
* {{ font-family: {mono}; color: {text}; }}
#root {{ background: {bg}; }}
#nowplaying {{ background: {bg}; }}

/* ---- Statuszeile unten ---- */
#mini {{ color: {dim}; font-size: {mini}px; padding: {u}px {g}px {g2}px {g}px; }}

/* ---- Player-Beschriftungen ---- */
#nptitle  {{ color: {text}; font-size: {nptitle}px; }}
#npartist {{ color: {dim};  font-size: {npartist}px; letter-spacing: 1px; }}
#nplive   {{ color: {live}; font-size: {nplive}px; letter-spacing: 5px; }}
#nptime   {{ color: {dim};  font-size: {nptime}px; }}
#transport     {{ color: {dim};  font-size: {transport}px; }}
#transportplay {{ color: {text}; font-size: {transportplay}px; }}
#nexthead {{ color: {faint}; font-size: {nexthead}px; letter-spacing: 5px; }}
#nextidx  {{ color: {faint}; font-size: {nextidx}px; }}
#nextrow  {{ color: {dim};  font-size: {nextrow}px; }}
#nextartist {{ color: {faint}; font-size: {nextartist}px; }}

/* ---- Navigation (Drawer) ---- */
#drawer {{ background: transparent; }}
#tabbar {{ background: transparent; }}
#drawersub {{ color: {dim}; font-size: {sub}px; letter-spacing: 2px; padding: {u}px {g}px {ut}px {g}px; }}
#drawerlist {{ background: transparent; border: none; outline: none; }}
#drawerlist::item {{ color: {dim}; padding: {rowv}px {g}px; font-size: {row}px; }}
#drawerlist::item:selected {{ background: {sel}; color: #000000; }}
#drawerlist::item:disabled {{ color: {faint}; font-size: {sub}px; letter-spacing: 3px;
                              padding: {subt}px {g}px {subb}px {g}px; }}


/* ---- Modal (Aktionen) ---- */
#overlay {{ background: transparent; }}
#modalpanel {{ background: {bg}; border: 2px solid {line}; }}
#modaltitle {{ color: {dim}; font-size: {sub}px; letter-spacing: 3px;
               padding: {pgt}px {pg}px {ut}px {pg}px; }}
#modallist {{ background: transparent; border: none; outline: none; }}
#modallist::item {{ color: {text}; padding: {rowv}px {pg}px; font-size: {row}px; }}
#modallist::item:selected {{ background: {sel}; color: #000000; }}
#modallist::item:disabled {{ color: {faint}; font-size: {sub}px; letter-spacing: 3px;
                             padding: {subt}px {pg}px {subb}px {pg}px; }}

/* ---- Eingabe ---- */
#input {{ background: transparent; color: {text}; border: none; border-bottom: 2px solid {text};
          padding: 14px 2px; font-size: {input}px; }}

QScrollBar:vertical {{ background: transparent; width: 4px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {line}; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
""".format(
    mono=MONO, bg=c.BG, sel=c.BG_CARD_SEL, line=c.LINE,
    text=c.TEXT, dim=c.TEXT_DIM, faint=c.TEXT_FAINT, live=c.LIVE,
    g=c.GUTTER, g2=c.GUTTER - 10, pg=c.PANEL_GUTTER, u=c.UNIT, ut=c.UNIT // 2,
    pgt=c.UNIT * 3, row=c.FS_ROW, sub=c.FS_SUB, mini=c.FS_MINI, input=c.FS_INPUT,
    rowv=c.ROW_PAD_V, subt=c.SUB_PAD_T, subb=c.SUB_PAD_B,
    nptitle=c.FS_NP_TITLE, npartist=c.FS_NP_ARTIST, nplive=c.FS_NP_LIVE, nptime=c.FS_NP_TIME,
    transport=c.FS_TRANSPORT, transportplay=c.FS_TRANSPORT_PLAY,
    nexthead=c.FS_NEXT_HEAD, nextidx=c.FS_NEXT_IDX, nextrow=c.FS_NEXT_ROW, nextartist=c.FS_NEXT_ARTIST,
)
