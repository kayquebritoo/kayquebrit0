"""Testes do Lume: origem (Pessoal/Hotel), filtro e ordem. Rodar: ACERVO_DIR=$(mktemp -d)/Acervo python3 -m unittest test_origem"""
import os, sqlite3, tempfile, unittest
os.environ.setdefault("ACERVO_DIR", os.path.join(tempfile.mkdtemp(), "Acervo"))
import numpy as np
import acervo
from acervo_midias import Catalogo


def vec(x):
    v = np.zeros(512, np.float16); v[0] = x; v[1] = (1 - x * x) ** 0.5; return v


class Origem(unittest.TestCase):
    def setUp(self):
        acervo.HOME.mkdir(parents=True, exist_ok=True)
        if acervo.DB.exists(): acervo.DB.unlink()
        # banco "antigo": sem coluna origem
        c = sqlite3.connect(acervo.DB)
        c.execute("CREATE TABLE arquivos (id INTEGER PRIMARY KEY, caminho TEXT UNIQUE, tipo TEXT, tamanho INTEGER, modificado REAL, quadros INTEGER DEFAULT 0)")
        c.execute("CREATE TABLE quadros (id INTEGER PRIMARY KEY, arquivo_id INTEGER, segundo REAL, vetor BLOB)")
        dados = [(1, "SSD/Atalaia Vip/a.jpg", 100.0, 0.9), (2, "Drive/Hotel/b.jpg", 300.0, 0.9), (3, "Drive/Hotel/c.jpg", 200.0, 0.9), (4, "SSD/d.jpg", 400.0, 0.5)]
        for i, caminho, mod, x in dados:
            c.execute("INSERT INTO arquivos VALUES(?,?,?,?,?,1)", (i, caminho, "foto", 10, mod))
            c.execute("INSERT INTO quadros(arquivo_id,segundo,vetor) VALUES(?,0,?)", (i, vec(x).tobytes()))
        c.commit(); c.close()
        acervo.conn().close()
        self.idx = acervo.Indice()

    def test_migracao_rotula_sem_reindexar(self):
        c = sqlite3.connect(acervo.DB)
        got = dict(c.execute("SELECT id, origem FROM arquivos"))
        self.assertEqual(got, {1: "Pessoal", 2: "Hotel", 3: "Hotel", 4: "Pessoal"})
        self.assertEqual(c.execute("SELECT count(*) FROM quadros").fetchone()[0], 4)
        acervo.conn().close()  # idempotente
        self.assertEqual(dict(c.execute("SELECT id, origem FROM arquivos")), got)

    def test_filtro_por_origem(self):
        q = np.zeros(512, np.float32); q[0] = 1
        self.assertEqual({r["caminho"] for r in self.idx.buscar(q, origem="Hotel")}, {"Drive/Hotel/b.jpg", "Drive/Hotel/c.jpg"})
        self.assertEqual({r["caminho"] for r in self.idx.buscar(q, origem="Pessoal")}, {"SSD/Atalaia Vip/a.jpg", "SSD/d.jpg"})
        self.assertEqual(len(self.idx.buscar(q)), 4)

    def test_empate_estavel_sem_priorizar_data(self):
        q = np.zeros(512, np.float32); q[0] = 1
        ids = [r["caminho"] for r in self.idx.buscar(q)]
        # a,b,c têm a mesma nota (0.9): ordem do índice; d (0.5) por último
        self.assertEqual(ids, ["SSD/Atalaia Vip/a.jpg", "Drive/Hotel/b.jpg", "Drive/Hotel/c.jpg", "SSD/d.jpg"])

    def test_precisao_antes_do_arredondamento(self):
        notas = np.array([.9003, .9001, .9004, .9002])
        self.assertEqual(self.idx.ordenar(notas).tolist(), [2, 0, 3, 1])

    def test_videos_brutos(self):
        from acervo_midias import video_bruto
        for nome in ['Drive/Captações/praia.mp4','DCIM/IMG_1234.MOV','C0021.MP4','DJI_20261217_0001.MP4']:
            self.assertTrue(video_bruto(nome),nome)
        for nome in ['Editados/C0021.MP4','Brutos/Reel_final.mp4','Exportações/promo.mp4','video.mp4']:
            self.assertFalse(video_bruto(nome),nome)

    def test_editado_fora_da_busca_e_catalogo(self):
        for aid, nome in [(5,"Editados/C0005.mp4"), (6,"Brutos/C0006.mp4")]:
            self.idx.adicionar(aid,nome,"video",500,123,"Hotel",[(aid,0,vec(.99))])
        self.assertEqual([r["id"] for r in self.idx.buscar(vec(.99),tipo="video")],[6])
        self.assertEqual([r["id"] for r in Catalogo(self.idx).buscar(tipo="video")["resultados"]],[6])

    def test_pizza_sem_montagem_ou_proxy_mesmo_sem_original(self):
        nomes = ["Praca-16-07-musica.mp4","C1000_Proxy.MOV","Proxies/C1001.MP4",
                 "Proxy 720p/C1002.mp4","C1003S03.MP4","C1004-540p.mp4",
                 "C1005 (proxy).mov","C1006_lowres.mp4","C1007.MP4"]
        cat = Catalogo(self.idx)
        for aid,nome in enumerate(nomes,10):
            self.idx.adicionar(aid,"Drive/Captações/"+nome,"video",500,123,"Hotel",[(aid,0,vec(.9))])
            cat.adicionar(self.idx,aid)
        for lista in [self.idx.buscar(vec(.9),tipo="video"),cat.buscar(tipo="video")["resultados"],
                      Catalogo(self.idx).buscar(tipo="video")["resultados"]]:
            self.assertEqual([r["id"] for r in lista],[18])

    def test_catalogo_recentes_primeiro_e_filtro(self):
        cat = Catalogo(self.idx)
        self.assertEqual([r["caminho"] for r in cat.buscar()["resultados"]][0], "SSD/d.jpg")
        self.assertEqual(cat.buscar(origem="Hotel")["total"], 2)


if __name__ == "__main__":
    unittest.main()
