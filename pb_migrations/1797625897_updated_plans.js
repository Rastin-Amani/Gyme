/// <reference path="../pb_data/types.d.ts" />
migrate((app) => {
  const collection = app.findCollectionByNameOrId("pbc_4263585338")

  // add field
  collection.fields.addAt(11, new Field({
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
  collection.fields.addAt(12, new Field({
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

  // add field
  collection.fields.addAt(13, new Field({
    "cascadeDelete": false,
    "collectionId": "_pb_users_auth_",
    "help": "",
    "hidden": false,
    "id": "relation1062825420",
    "maxSelect": 1,
    "minSelect": 0,
    "name": "coach",
    "presentable": false,
    "required": false,
    "system": false,
    "type": "relation"
  }))

  return app.save(collection)
}, (app) => {
  const collection = app.findCollectionByNameOrId("pbc_4263585338")

  // remove field
  collection.fields.removeById("relation1314505826")

  // remove field
  collection.fields.removeById("relation1187417575")

  // remove field
  collection.fields.removeById("relation1062825420")

  return app.save(collection)
})
