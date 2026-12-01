-- #225: import each FBX listed in %AR225_OUT%/jobs.txt ("label|path") with the 3ds Max FBX importer and write
-- <label>.txt: per geometry node (sorted by name) class, poly-view degree counts, snapshot mesh vertices
-- (world, m), faces (vertex index triple + matID) and channel-1 map faces. Read-only: never saves a file.
(
  local outp = systemTools.getEnvVariable "AR225_OUT"
  if outp == undefined then throw "AR225_OUT not set"
  fn g x = formattedPrint x format:".9g"
  local jf = openFile (outp + "/jobs.txt") mode:"r"
  local jobs = #()
  while not eof jf do (local ln = readLine jf; if ln != "" do append jobs (filterString ln "|"))
  close jf
  local dlog = createFile (outp + "/done.txt")
  try (
  for j in jobs do (
    local label = j[1]
    local path = j[2]
    local t0 = timeStamp()
    resetMaxFile #noPrompt
    FBXImporterSetParam "ResetImport"
    FBXImporterSetParam "Mode" #create
    FBXImporterSetParam "ConvertUnit" "m"
    FBXImporterSetParam "SmoothingGroups" true
    FBXImporterSetParam "Animation" false
    local ok = importFile path #noPrompt using:FBXIMP
    local fs = createFile (outp + "/" + label + ".txt")
    format "IMPORT %\n" ok to:fs
    local geo = for o in geometry where superclassof o == GeometryClass collect o
    local names = sort (for o in geo collect o.name)
    for nm in names do (
      local o = getNodeByName nm exact:true
      format "N %|%\n" nm (classof o) to:fs
      if classof o == Editable_Poly then (
        local nf = polyop.getNumFaces o
        local nonTri = 0
        for f = 1 to nf do if (polyop.getFaceDeg o f) != 3 do nonTri += 1
        format "P % %\n" nf nonTri to:fs
      ) else if classof o == Editable_mesh then (
        format "P % 0 mesh\n" o.numfaces to:fs
      ) else format "P ? ? %\n" (classof o) to:fs
      local m = snapshotAsMesh o
      format "C % %\n" m.numverts m.numfaces to:fs
      for v = 1 to m.numverts do (local p = getVert m v; format "v % % %\n" (g p.x) (g p.y) (g p.z) to:fs)
      for f = 1 to m.numfaces do (
        local fc = getFace m f
        format "f % % % %\n" (fc.x as integer) (fc.y as integer) (fc.z as integer) (getFaceMatID m f) to:fs
      )
      if meshop.getMapSupport m 1 then (
        for f = 1 to m.numfaces do (
          local tf = meshop.getMapFace m 1 f
          local a = meshop.getMapVert m 1 (tf.x as integer)
          local b = meshop.getMapVert m 1 (tf.y as integer)
          local c = meshop.getMapVert m 1 (tf.z as integer)
          format "t % % % % % %\n" (g a.x) (g a.y) (g b.x) (g b.y) (g c.x) (g c.y) to:fs
        )
      )
      delete m
    )
    close fs
    format "% % ms\n" label (timeStamp() - t0) to:dlog
    flush dlog
  )
  ) catch (
    local ef = createFile (outp + "/error.txt")
    format "%\n" (getCurrentException()) to:ef
    close ef
  )
  format "ALL_DONE\n" to:dlog
  close dlog
)
