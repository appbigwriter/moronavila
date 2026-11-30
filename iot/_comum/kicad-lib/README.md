# Biblioteca KiCad compartilhada

- `moronavila.kicad_sym`: símbolos próprios (carregador CN3722 do mini nobreak e outros que não estão na biblioteca padrão; o PZEM-016 e o XKC-Y25 ficam fora da placa, ligados por borne).
- `moronavila.pretty/`: footprints próprios.
- `3d/`: modelos 3D.

Peças da LCSC/JLCPCB entram aqui com o easyeda2kicad:

```powershell
easyeda2kicad --full --lcsc_id=<codigo-LCSC> --output iot/_comum/kicad-lib/moronavila
```

Em cada projeto KiCad, adicione esta biblioteca como biblioteca do projeto (caminho relativo `${KIPRJMOD}/../../_comum/kicad-lib/`), não como global.
