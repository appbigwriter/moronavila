# Alternativa: placa própria com PZEM-016

Guardada, não é o caminho principal. Desde 30/11/2026 a medição de energia é feita com disjuntores inteligentes Aitek Alpha-705, um por circuito (ver `../README.md`).

Esta placa (ESP32-C3 + 1 a 8 PZEM-016 em RS485, fonte HLK-PM01) volta a valer se o Aitek não servir, por exemplo:
- a precisão medida na bancada não for aceitável;
- não der para ler o aparelho pela rede local, sem a nuvem Tuya;
- algum chuveiro passar para 220 V bifásico (fase + fase), que o Alpha-705 não aceita.

O que está aqui saiu da revisão A (relatório em `../docs/relatorio-rev-a.md`):
- `hardware/`: circuito em SKiDL, esquemático, placa roteada (DRC sem erros), BOM, CPL e Gerbers. Não foi pedida a nenhum fabricante.
- `firmware/`: firmware PlatformIO (compila sem avisos; testes `native` ainda não executados por falta de g++).

Os scripts usam caminhos relativos à própria pasta, então continuam funcionando daqui. A migração `supabase/migrations/20261201_iot_energia.sql` e o contrato MQTT valem para as duas soluções.
