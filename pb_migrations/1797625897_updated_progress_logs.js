/// <reference path="../pb_data/types.d.ts" />
migrate((app) => {
  const collection = app.findCollectionByNameOrId("pbc_422761700")

  // add field
  collection.fields.addAt(17, new Field({
    "cascadeDelete": false,
    "collectionId": "pbc_699394385",
    "help": "",
    "hidden": false,
    "id": "relation1314505826",
    "maxSelect": 1,
    "minSelect": 0,
    "name": "tenant",
    "presentable": false,
    "required": false,
    "system": false,
    "type": "relation"
  }))

  // add field
  collection.fields.addAt(18, new Field({
    "cascadeDelete": false,
    "collectionId": "pbc_1701324356",
    "help": "",
    "hidden": false,
    "id": "relation1187417575",
    "maxSelect": 1,
    "minSelect": 0,
    "name": "trainee",
    "presentable": false,
    "required": false,
    "system": false,
    "type": "relation"
  }))

  return app.save(collection)
}, (app) => {
  const collection = app.findCollectionByNameOrId("pbc_422761700")

  // remove field
  collection.fields.removeById("relation1314505826")

  // remove field
  collection.fields.removeById("relation1187417575")

  return app.save(collection)
})
