// Run the same interpreter, archive and bridge as the published tab, without network or credentials.
const fs=require("node:fs"), path=require("node:path"), os=require("node:os");
const zlib=require("node:zlib");
const site=path.resolve(process.argv[2] || "gh-pages");
const runtime=fs.mkdtempSync(path.join(os.tmpdir(),"ri-wasm-"));
async function test(){
  for (const name of ["pyodide.js","pyodide.asm.js","pyodide-lock.json","python_stdlib.zip"]) {
    fs.copyFileSync(path.join(site,"runtime",name),path.join(runtime,name));
  }
  fs.writeFileSync(path.join(runtime,"pyodide.asm.wasm"),zlib.gunzipSync(fs.readFileSync(path.join(site,"runtime","python.wasm.gz"))));
  const {loadPyodide}=require(path.join(runtime,"pyodide.js"));
  const py=await loadPyodide({indexURL:runtime});
  py.unpackArchive(new Uint8Array(fs.readFileSync(path.join(site,"app.zip"))),"zip",{extractDir:"/app"});
  py.runPython("import sys\nsys.path.insert(0,'/app')\nimport bridge\nbridge.start()");
  py.runPython(fs.readFileSync(path.join(__dirname,"test_session.py"),"utf8"));
}
test().catch(e=>{console.error(e.message.slice(-2000));process.exitCode=1})
  .finally(()=>fs.rmSync(runtime,{recursive:true,force:true}));
