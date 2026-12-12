

def test_que_se_conecte_un_amigo_no_cuenta_como_resultado_de_la_mineria():
    import cv2
    import numpy as np
    from core import chat
    t = (chat.plantillas()["online"] * 255).astype("uint8")
    antes = np.zeros((600, 800, 3), np.uint8)
    despues = antes.copy()
    # la línea «X está online.» y, a su izquierda, el nombre del amigo (más texto rosa)
    y, x = 520, 148
    for dy in range(t.shape[0]):
        for dx in range(t.shape[1]):
            if t[dy, dx]:
                despues[y + dy, x + dx] = chat.COLOR
    despues[y:y + 8, 110:143] = chat.COLOR
    assert not chat.crecio(antes, despues)
    otro = antes.copy()
    otro[540:548, 110:300] = chat.COLOR                # una línea de texto cualquiera sí cuenta
    assert chat.crecio(antes, otro)
