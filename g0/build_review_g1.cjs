// Run from the project root. Input is the private panel produced by export_g1.py.
const fs = require('fs')
const sharp = require('sharp')
const [input, output] = process.argv.slice(2)
async function build() {
  const data = JSON.parse(fs.readFileSync(input))
  const catalog = JSON.parse(fs.readFileSync('web/layout-editor/data/object_catalog.json'))
  data.icons = {}
  for (const folder of ['buildings','traps']) {
    for (const obj of catalog[folder]) {
      const file = 'assets/capital/'+folder+'/'+obj.asset+'.svg'
      const png = await sharp(file).resize(104,104,{fit:'inside'}).png({palette:true,colours:96}).toBuffer()
      data.icons[obj.name] = [obj.width,'data:image/png;base64,'+png.toString('base64')]
    }
  }
  for (const [,a,b] of data.pairs) {
    for (const [k] of [...a,...b]) if (!data.icons[k]) throw Error(k)
  }
  const html = fs.readFileSync('g0/review_g1.html','utf8')
  fs.writeFileSync(output,html.replace('__PAYLOAD__',()=>JSON.stringify(data).replace(/</g,'\\u003c')),{flag:'wx'})
}
build().catch(e=>{console.error(e);process.exitCode=1})
