-- R247: import each FBX with the Autodesk FBX importer and dump UCX_* nodes (world-space snapshotAsMesh).
-- Jobs file (env R247_JOBS): one "fbx_path|out_json" per line. Never saves a scene.
fn r247_fmt v = (formattedPrint v format:".9g")

fn r247_dump fbxPath outPath = (
    resetMaxFile #noPrompt
    FBXImporterSetParam "Mode" #create
    local ok = importFile fbxPath #noPrompt using:FBXIMP
    local f = createFile outPath
    format "{\"fbx\":\"%\",\"import_ok\":%,\"system_type\":\"%\",\"system_scale\":%,\"meshes\":[" \
        (substituteString fbxPath "\\" "/") (if ok then "true" else "false") (units.SystemType as string) \
        (r247_fmt units.SystemScale) to:f
    local first = true
    for n in objects where (matchPattern n.name pattern:"UCX_*") and (canConvertTo n TriMeshGeometry) do (
        local m = snapshotAsMesh n
        if not first do format "," to:f
        first = false
        format "{\"name\":\"%\",\"class\":\"%\",\"verts\":[" n.name ((classOf n.baseObject) as string) to:f
        for i = 1 to m.numVerts do (
            local p = getVert m i
            if i > 1 do format "," to:f
            format "[%,%,%]" (r247_fmt p.x) (r247_fmt p.y) (r247_fmt p.z) to:f
        )
        format "],\"tris\":[" to:f
        for i = 1 to m.numFaces do (
            local t = getFace m i
            if i > 1 do format "," to:f
            format "[%,%,%]" ((t.x as integer) - 1) ((t.y as integer) - 1) ((t.z as integer) - 1) to:f
        )
        format "]}" to:f
        delete m
    )
    format "]}\n" to:f
    close f
)

(
    local jobsPath = systemTools.getEnvVariable "R247_JOBS"
    local errPath = jobsPath + ".error.txt"
    try (
        local jf = openFile jobsPath
        while not eof jf do (
            local line = readLine jf
            if line.count > 0 do (
                local parts = filterString line "|"
                r247_dump parts[1] parts[2]
            )
        )
        close jf
        local d = createFile (jobsPath + ".done")
        format "done\n" to:d
        close d
    ) catch (
        local e = createFile errPath
        format "%\n" (getCurrentException()) to:e
        close e
    )
    resetMaxFile #noPrompt
)
