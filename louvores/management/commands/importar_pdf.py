from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from louvores.importacao import extrair_louvores
from louvores.models import Louvor
from louvores.servicos import titulo_em_uso


class Command(BaseCommand):
    help = (
        "Importa louvores de um PDF com letra e cifra juntas. Não cria títulos "
        "duplicados e marca para revisão as extrações incompletas."
    )

    def add_arguments(self, parser):
        parser.add_argument("caminho", help="Caminho do arquivo PDF.")
        parser.add_argument(
            "--simular",
            action="store_true",
            help="Mostra o que seria importado, sem gravar no banco.",
        )

    def handle(self, *args, caminho, simular, **opcoes):
        arquivo = Path(caminho)
        if not arquivo.is_file():
            raise CommandError(f"Arquivo não encontrado: {arquivo}")
        try:
            extraidos, paginas_sem_texto = extrair_louvores(arquivo)
        except Exception as erro:  # PDF corrompido ou protegido
            raise CommandError(f"Não foi possível ler o PDF: {erro}") from erro

        criados = revisar = 0
        duplicados, vazios, falhas = [], [], []
        titulos_vistos = set()

        with transaction.atomic():
            for louvor in extraidos:
                chave = louvor.titulo.casefold()
                if louvor.falha:
                    falhas.append(f"{louvor.titulo} ({louvor.falha})")
                    continue
                if not louvor.conteudo or not louvor.parece_louvor:
                    vazios.append(louvor.titulo)
                    continue
                if chave in titulos_vistos or titulo_em_uso(louvor.titulo):
                    duplicados.append(louvor.titulo)
                    continue
                titulos_vistos.add(chave)
                if not simular:
                    Louvor.objects.create(
                        titulo=louvor.titulo,
                        autor=louvor.autor,
                        conteudo=louvor.conteudo,
                        revisar=louvor.revisar,
                    )
                criados += 1
                if louvor.revisar:
                    revisar += 1
                    motivos = "; ".join(louvor.motivos_revisao)
                    self.stdout.write(self.style.WARNING(f"  revisar: {louvor.titulo} ({motivos})"))
                else:
                    self.stdout.write(f"  ok: {louvor.titulo}")
            if simular:
                transaction.set_rollback(True)

        for titulo in duplicados:
            self.stdout.write(f"  já existe, ignorado: {titulo}")
        for descricao in falhas:
            self.stdout.write(self.style.ERROR(f"  falhou: {descricao}"))
        for titulo in vazios:
            self.stdout.write(f"  sem letra de louvor (capa ou texto solto), ignorado: {titulo}")
        if paginas_sem_texto:
            paginas = ", ".join(map(str, paginas_sem_texto))
            self.stdout.write(self.style.WARNING(
                f"  páginas sem texto (imagem escaneada?): {paginas}"
            ))

        prefixo = "[simulação] " if simular else ""
        self.stdout.write(self.style.SUCCESS(
            f"{prefixo}{criados} louvor(es) importado(s), {revisar} marcado(s) para revisão, "
            f"{len(duplicados)} duplicado(s), {len(vazios)} sem letra ignorado(s) e {len(falhas)} falha(s)."
        ))
