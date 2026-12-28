# `src/data`

Layer 2. Whole-file reads and writes and folder listings (`io`), codecs (LZ4, inflate/deflate), sector region files and zip archives, images, audio, models and their importers (glTF, `.bbmodel`), serialisation (NBT, name tables, typed-array blobs), virtual file system and packs, asset database.

44 files in 16 sub-areas. Generated from the file headers by `tools/gen_module_docs.py`: edit the header, not this page.

Read more: [problems: data and voxel](../handbook/problems/data-voxel.md).

## `src/data/archive`

Container formats read byte by byte: sector-based region files and zip archives.

| File | What it does |
|---|---|
| `region_file.axle` | sector-addressed files of many small records: a grid of chunk slots in fixed-size sectors. |
| `zip_reader.axle` | reads entries out of a zip archive (a jar, an asset pack) without loading it. |

## `src/data/assets`

The asset database: stable ids, typed kinds, dependencies and image assets.

| File | What it does |
|---|---|
| `asset_db.axle` | the asset database: every file a game uses, by logical path, with an id, a kind and a version. |
| `asset_kind.axle` | what an asset is, and the number that names it. |
| `image_assets.axle` | pictures by name, loaded once. |

## `src/data/audio`

Audio clips and the WAV codec.

| File | What it does |
|---|---|
| `clip.axle` | decoded audio: interleaved f32 frames at a sample rate. |
| `wav.axle` | the RIFF/WAVE codec: bytes to an `AudioClip` and back. |

## `src/data/codec`

Compression: LZ4, deflate, and inflate (a plain one and a table-driven fast one).

| File | What it does |
|---|---|
| `deflate.axle` | compresses bytes into a zlib stream. |
| `deflate_tables.axle` | the length and distance code tables that RFC 1951 shares between both directions. |
| `inflate.axle` | decompresses a zlib stream (RFC 1950 around RFC 1951 deflate). |
| `inflate_fast.axle` | a table-driven deflate decoder for streams that are many megabytes in total. |
| `lz4.axle` | the LZ4 block stream (the framing of the lz4-java `LZ4BlockOutputStream`) and its block format. |

## `src/data/image`

Pictures as RGBA pixels, and PNG.

| File | What it does |
|---|---|
| `image.axle` | a picture as 8-bit RGBA pixels. |
| `png.axle` | reads and writes PNG files. |

## `src/data/io`

Whole files and positional reads and writes on disk.

| File | What it does |
|---|---|
| `files.axle` | whole files in and out of a `ByteBuf`, and images by path. |
| `random_file.axle` | positional reads and writes of a file on disk, without loading it. |

## `src/data/io/dirs`

Listing the files of a folder.

| File | What it does |
|---|---|
| `data_dirs.axle` | the files inside a folder. |

## `src/data/io/dirs/posix`

The Linux side of the folder seam.

| File | What it does |
|---|---|
| `sys_files.axle` | the platform seam that lists the files of a directory, on Linux. |

## `src/data/io/dirs/win32`

The Windows side of the folder seam.

| File | What it does |
|---|---|
| `sys_files.axle` | the platform seam that lists the files of a directory, on Windows. |
| `win32_find.axle` | listing the files of a directory with `FindFirstFileA`, Windows only. |

## `src/data/io/posix`

The Linux side of opening a file by name.

| File | What it does |
|---|---|
| `sys_stream.axle` | the platform seam that opens a C stream by name, on Linux. |

## `src/data/io/win32`

The Windows side of opening a file by name: UTF-16 names.

| File | What it does |
|---|---|
| `sys_stream.axle` | the platform seam that opens a C stream by name, on Windows. |
| `win32_stream.axle` | opening a C stream by its Unicode name with `_wfopen`, Windows only. |

## `src/data/json`

A JSON parser, writer and document model.

| File | What it does |
|---|---|
| `json_doc.axle` | a JSON document as an arena of nodes. |
| `json_parse.axle` | JSON text to a `JsonDoc`, strictly as RFC 8259 defines it. |
| `json_write.axle` | a `JsonDoc` value back to JSON text. |

## `src/data/model`

Models as plain data: meshes, generated shapes, materials, nodes, skins and clips.

| File | What it does |
|---|---|
| `mesh.axle` | triangle geometry as flat arrays, the form importers produce and renderers consume. |
| `mesh_shapes.axle` | meshes made in code: box, sphere and plane. |
| `model_anim.axle` | skins and animation clips as plain data, for the animation system of the sim layer to consume. |
| `model_asset.axle` | an imported model: meshes, materials, a node tree, skins, clips and textures. |

## `src/data/model/importers`

Model files to a `ModelAsset`: glTF 2.0 and bbmodel.

| File | What it does |
|---|---|
| `bbmodel_import.axle` | Blockbench (`.bbmodel`) models to a `ModelAsset`. |
| `gltf_file.axle` | the container of a glTF 2.0 model: its JSON, its binary buffers, and typed reads of accessors. |
| `gltf_import.axle` | glTF 2.0 (`.gltf` and `.glb`) to a `ModelAsset`. |
| `gltf_scene.axle` | the node tree, skins and animations of a glTF file. |

## `src/data/serial`

Binary serialisation: the NBT reader and writer, and the name table.

| File | What it does |
|---|---|
| `array_blob.axle` | a flat binary container of typed arrays, written and read back in one fixed order. |
| `name_table.axle` | names to small integers, in flat arrays that many threads may read at once. |
| `nbt_reader.axle` | a pull parser for NBT, the binary tree format of Minecraft saves and many tools. |
| `nbt_writer.axle` | builds an NBT document into a byte buffer. |

## `src/data/vfs`

Files by name: the virtual file system (paths, disk, memory and archive mounts, listings) and packs.

| File | What it does |
|---|---|
| `pack_source.axle` | a pack of files read by name: a zip archive, or a directory with an index. |
| `vfs.axle` | the virtual file system: layered mounts under one tree of logical paths. |
| `vfs_archive.axle` | a set of files by path, and the container format that stores it in one `ByteBuf`. |
| `vfs_listing.axle` | the names found in one directory of the virtual file system. |
| `vfs_mount.axle` | one source of files in the virtual file system. |
| `vfs_path.axle` | logical paths of the virtual file system. |
