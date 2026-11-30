# Pré-build do PlatformIO: se include/credenciais.h não existir, copia o modelo
# de _comum/credenciais.exemplo.h. O arquivo copiado está no .gitignore e deve
# ser preenchido com a rede IoT e o usuário/senha MQTT desta placa antes de gravar.
import os
import shutil

Import("env")  # noqa: F821 (injetado pelo PlatformIO)

projeto = env.subst("$PROJECT_DIR")  # noqa: F821
destino = os.path.join(projeto, "include", "credenciais.h")
modelo = os.path.normpath(os.path.join(projeto, "..", "..", "_comum", "credenciais.exemplo.h"))

if not os.path.exists(destino) and os.path.exists(modelo):
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    shutil.copyfile(modelo, destino)
    print("credenciais.h criado a partir do modelo: preencha antes de gravar a placa")
