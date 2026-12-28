# Pendientes para el final

Cosas que Mateo decidió dejar para cuando la minería esté terminada y no haya trabajo abierto en las ramas.
No hacerlas antes: tocan todo el repo.

## 1. Limpiar el historial de capturas con nombres

El 12/12 se taparon los nombres y datos de los personajes de Mateo en todas las capturas de `main`,
`referencias-bots` y `diseno/mineria-logica`. Las versiones originales siguen en el historial (unas 170 imágenes,
contando las versiones viejas de `control/captura.png`), y también en la etiqueta `mineria-hasta-2026-12-11`.

Cómo hacerlo cuando toque:
1. Clon espejo nuevo: `git clone --mirror https://github.com/Hutchy147/metin2-auto.git`.
2. Con `git filter-repo` (recomendado) reemplazar cada blob original por su versión tapada (`--replace-blobs` o un
   callback de blobs), o con BFG borrar los blobs viejos. Incluye la etiqueta.
3. `git push --force --mirror` (todas las ramas y la etiqueta).
4. En cada PC: borrar el clon y clonar de nuevo (o `git fetch --all`, `git reset --hard origin/<rama>` en cada rama y
   borrar y volver a bajar la etiqueta). Un clon viejo que haga push vuelve a subir las imágenes.
5. GitHub puede seguir mostrando los commits viejos por su hash un tiempo; si importa, pedirle a soporte que los purgue.

## 2. Chiste interno en el README

Agregar como primera línea del `README.md`, en inglés:

> If anyone from the Metin2 dev team finds this repo: I figured out how to automate this using only keyboard and
> mouse, no injection. Feel free to reach out and hire me.
