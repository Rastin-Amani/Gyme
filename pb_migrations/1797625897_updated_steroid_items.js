/// <reference path="../pb_data/types.d.ts" />
migrate((app) => {
  const collection = app.findCollectionByNameOrId("pbc_4235102092")

  // add field
  collection.fields.addAt(10, new Field({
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
  collection.fields.addAt(11, new Field({
    "cascadeDelete": false,
    "collectionId": "pbc_4263585338",
    "help": "",
    "hidden": false,
    "id": "relation3713686397",
    "maxSelect": 1,
    "minSelect": 0,
    "name": "plan",
    "presentable": false,
    "required": false,
    "system": false,
    "type": "relation"
  }))

  return app.save(collection)
}, (app) => {
  const collection = app.findCollectionByNameOrId("pbc_4235102092")

  // remove field
  collection.fields.removeById("relation1314505826")

  // remove field
  collection.fields.removeById("relation3713686397")

  return app.save(collection)
})
